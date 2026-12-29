import html
import json
import random
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Iterator
from urllib.parse import parse_qs, urlparse

import requests
from requests.adapters import HTTPAdapter
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

VLU_BASE = "https://online.vlu.edu.vn"
SURVEY_HOST = "https://survey.vlu.edu.vn"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


class VLUError(Exception):
    pass


def _build_session() -> requests.Session:
    sess = requests.Session()
    sess.verify = False
    sess.headers.update({"User-Agent": USER_AGENT})
    adapter = HTTPAdapter(pool_connections=16, pool_maxsize=16)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    return sess


class VLUClient:
    def __init__(self) -> None:
        self.session = _build_session()
        self.student_id = ""
        self.student_name = ""

    def login(self, username: str, password: str) -> dict:
        username = username.strip()
        if not username or not password:
            raise VLUError("Vui lòng nhập đầy đủ Mã sinh viên và Mật khẩu.")

        try:
            self.session.get(f"{VLU_BASE}/Login", timeout=(6, 20))
            resp = self.session.post(
                f"{VLU_BASE}/Login",
                data={"txtTaiKhoan": username, "txtMatKhau": password},
                timeout=(6, 20),
                allow_redirects=True,
            )
        except (requests.ConnectTimeout, requests.ConnectionError) as exc:
            raise VLUError(
                "Không thể kết nối tới online.vlu.edu.vn — hiện tường lửa VLU đang tạm chặn IP quốc tế / Cloud nước ngoài (như máy chủ Vercel Singapore) hoặc hệ thống trường đang bảo trì. Vui lòng thử lại sau khi trường mở lại kết nối quốc tế, hoặc chạy bản Local trên mạng tại Việt Nam."
            ) from exc
        except requests.RequestException as exc:
            raise VLUError(f"Không thể kết nối tới online.vlu.edu.vn: {exc}") from exc

        if "/Login" in resp.url and "/Login/Logout" not in resp.text:
            err_match = re.search(r'<span[^>]*style="color:red"[^>]*>(.*?)</span>', resp.text, re.S | re.I)
            err_msg = html.unescape(re.sub(r"<[^>]+>", "", err_match.group(1))).strip() if err_match else ""
            raise VLUError(err_msg or "Đăng nhập thất bại. Vui lòng kiểm tra lại tài khoản hoặc mật khẩu.")

        self.student_id = username
        name_match = re.search(rf"{re.escape(username)}\s*\|\s*([^<]+)", resp.text)
        self.student_name = html.unescape(name_match.group(1)).strip() if name_match else username
        return {
            "student_id": self.student_id,
            "student_name": self.student_name,
        }

    def scan_surveys(self, check_status: bool = False) -> dict:
        """
        Scan /Home/Marks -> /Home/ShowMark -> /Home/ShowMarkDetailToType -> /Home/HienFormKhaoSat.
        Skips duplicate HienFormKhaoSat tokens when the first token already returns all class types.
        """
        marks_resp = self.session.get(f"{VLU_BASE}/Home/Marks", timeout=20)
        if "/Login" in marks_resp.url:
            raise VLUError("Phiên đăng nhập đã hết hạn.")

        if self.student_name == self.student_id:
            name_match = re.search(rf"{re.escape(self.student_id)}\s*\|\s*([^<]+)", marks_resp.text)
            if name_match:
                self.student_name = html.unescape(name_match.group(1)).strip()

        prog_select = re.search(
            r'<select[^>]*id="ddlStudyProgram"[^>]*>(.*?)</select>',
            marks_resp.text,
            re.S | re.I,
        )
        programs = []
        if prog_select:
            for m in re.finditer(
                r'<option[^>]*value="([^"]+)"[^>]*>(.*?)</option>', prog_select.group(1), re.S | re.I
            ):
                programs.append({
                    "id": html.unescape(m.group(1)).strip(),
                    "name": html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(),
                })

        surveys = []
        seen_keys = set()
        # Groups of tokens per course: list of (tokens_list, expected_types_set, prog_name, course_ref)
        token_groups: list[tuple[list[str], set[str], str, str]] = []

        for prog in programs:
            sm_resp = self.session.get(
                f"{VLU_BASE}/Home/ShowMark",
                params={
                    "StudyProgram": prog["id"],
                    "YearStudy": "0",
                    "TermID": "0",
                    "HeDiem": "undefined",
                },
                timeout=25,
            )
            sm_html = sm_resp.text

            direct_tokens = re.findall(r"HienFormKhaoSat\('([^']+)'\)", sm_html)
            for tok in direct_tokens:
                token_groups.append(([tok], set(), prog["name"], ""))

            detail_calls = re.findall(r"ShowMarkDetailLoai\('([^']+)','([^']*)'\)", sm_html)
            if detail_calls:
                def _fetch_detail(call_args: tuple[str, str]) -> tuple[str, str]:
                    curid, stid = call_args
                    r = self.session.get(
                        f"{VLU_BASE}/Home/ShowMarkDetailToType/{curid}",
                        params={"StudentID": stid or self.student_id},
                        timeout=20,
                    )
                    return curid, r.text

                with ThreadPoolExecutor(max_workers=6) as pool:
                    detail_results = list(pool.map(_fetch_detail, detail_calls))

                for curid, det_html in detail_results:
                    toks = re.findall(r"HienFormKhaoSat\('([^']+)'\)", det_html)
                    if toks:
                        unescaped_det = html.unescape(det_html).lower()
                        expected_types = set()
                        if "lý thuyết" in unescaped_det:
                            expected_types.add("lý thuyết")
                        if "thực hành" in unescaped_det:
                            expected_types.add("thực hành")
                        token_groups.append((toks, expected_types, prog["name"], curid))
                    self._parse_direct_links(det_html, prog["name"], curid, surveys, seen_keys)

            self._parse_direct_links(sm_html, prog["name"], "", surveys, seen_keys)

        if token_groups:
            def _fetch_course_group(
                group: tuple[list[str], set[str], str, str]
            ) -> list[tuple[str, str, str]]:
                toks, expected_types, prog_name, course_ref = group
                results = []
                # Fetch first token; on VLU, token[0] normally returns ALL lecturers (both LT & TH)
                r0 = self.session.get(f"{VLU_BASE}/Home/HienFormKhaoSat?ID={toks[0]}", timeout=20)
                first_html = r0.text
                results.append((first_html, prog_name, course_ref))

                if len(toks) > 1:
                    unescaped_first = html.unescape(first_html).lower()
                    found_types = set()
                    if "lý thuyết" in unescaped_first:
                        found_types.add("lý thuyết")
                    if "thực hành" in unescaped_first:
                        found_types.add("thực hành")
                    # Only fetch remaining tokens if expected class types weren't already covered
                    if not expected_types or not expected_types.issubset(found_types):
                        for extra_tok in toks[1:]:
                            rx = self.session.get(
                                f"{VLU_BASE}/Home/HienFormKhaoSat?ID={extra_tok}", timeout=20
                            )
                            results.append((rx.text, prog_name, course_ref))
                return results

            with ThreadPoolExecutor(max_workers=6) as pool:
                grouped_htmls = list(pool.map(_fetch_course_group, token_groups))

            for group_list in grouped_htmls:
                for form_html, prog_name, course_ref in group_list:
                    self._parse_form_html(form_html, prog_name, course_ref, surveys, seen_keys)

        if surveys:
            if check_status:
                keep_alive_sess = _build_session()
                for item in surveys:
                    keep_alive_sess.cookies.clear()
                    status_info = inspect_survey_status(item["url"], sess=keep_alive_sess)
                    item.update(status_info)
            else:
                for item in surveys:
                    item.update({
                        "status": "pending",
                        "status_label": "Chưa đánh giá",
                        "question_count": 0,
                    })

        return {
            "student_id": self.student_id,
            "student_name": self.student_name,
            "programs": programs,
            "surveys": surveys,
        }

    def _parse_form_html(
        self, form_html: str, program_name: str, course_ref: str, surveys: list, seen_keys: set
    ) -> None:
        title_match = re.search(r"<h4[^>]*>(.*?)</h4>", form_html, re.S | re.I)
        course_title = (
            html.unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip()
            if title_match
            else course_ref
        )
        course_title = re.sub(r"^Khảo sát môn học:\s*", "", course_title, flags=re.I)

        for row_match in re.finditer(r"<tr[^>]*>(.*?)</tr>", form_html, re.S | re.I):
            row_html = row_match.group(1)
            link_match = re.search(
                r'href="(https?://survey\.vlu\.edu\.vn/[^"]+)"', row_html, re.I
            )
            if not link_match:
                continue

            url = html.unescape(link_match.group(1)).strip()
            tds = [
                html.unescape(re.sub(r"<[^>]+>", "", td)).strip()
                for td in re.findall(r"<td[^>]*>(.*?)</td>", row_html, re.S | re.I)
            ]
            prof_id = tds[0] if len(tds) > 0 else ""
            prof_name = tds[1] if len(tds) > 1 else ""
            course_type = tds[2] if len(tds) > 2 else ""

            params = parse_survey_url(url)
            dedup_key = (
                params.get("SID", ""),
                params.get("ProfessorID", prof_id),
                params.get("classId", ""),
                params.get("YearStudy", ""),
                params.get("TermID", ""),
            )
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            surveys.append({
                "id": f"{params.get('SID', '')}__{params.get('ProfessorID', prof_id)}__{params.get('classId', '')}",
                "program_name": program_name,
                "course_title": course_title,
                "course_type": course_type,
                "professor_id": params.get("ProfessorID", prof_id),
                "professor_name": prof_name,
                "sid": params.get("SID", ""),
                "year_study": params.get("YearStudy", ""),
                "term_id": params.get("TermID", ""),
                "class_id": params.get("classId", ""),
                "url": url,
            })

    def _parse_direct_links(
        self, page_html: str, program_name: str, course_ref: str, surveys: list, seen_keys: set
    ) -> None:
        for m in re.finditer(r'href="(https?://survey\.vlu\.edu\.vn/[^"]+)"', page_html, re.I):
            url = html.unescape(m.group(1)).strip()
            params = parse_survey_url(url)
            dedup_key = (
                params.get("SID", ""),
                params.get("ProfessorID", ""),
                params.get("classId", ""),
                params.get("YearStudy", ""),
                params.get("TermID", ""),
            )
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)
            surveys.append({
                "id": f"{params.get('SID', '')}__{params.get('ProfessorID', '')}__{params.get('classId', '')}",
                "program_name": program_name,
                "course_title": course_ref or params.get("SID", ""),
                "course_type": "",
                "professor_id": params.get("ProfessorID", ""),
                "professor_name": params.get("ProfessorID", ""),
                "sid": params.get("SID", ""),
                "year_study": params.get("YearStudy", ""),
                "term_id": params.get("TermID", ""),
                "class_id": params.get("classId", ""),
                "url": url,
            })


def parse_survey_url(url: str) -> dict:
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    return {k: v[0] if v else "" for k, v in qs.items()}


def _open_survey_and_get_data(
    url: str, sess: requests.Session | None = None
) -> tuple[requests.Session, dict, dict]:
    params = parse_survey_url(url)
    if sess is None:
        sess = _build_session()

    r_get = sess.get(url, timeout=20)
    if r_get.status_code != 200:
        raise VLUError(f"Không thể mở trang khảo sát (HTTP {r_get.status_code}).")

    base_aspx = url.split("?")[0]
    payload = {
        "curClassId": params.get("classId", "1"),
        "sid": params.get("SID", ""),
        "studyYearId": params.get("YearStudy", ""),
        "termId": params.get("TermID", ""),
    }
    r_data = sess.post(
        f"{base_aspx}/GetData",
        json=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=20,
    )
    if r_data.status_code != 200:
        raise VLUError(f"Lỗi GetData (HTTP {r_data.status_code}).")

    raw_d = r_data.json().get("d")
    if not raw_d or raw_d == "False":
        return sess, params, {"_not_in_course": True}

    form_data = json.loads(raw_d) if isinstance(raw_d, str) else raw_d
    return sess, params, form_data


def inspect_survey_status(url: str, sess: requests.Session | None = None) -> dict:
    try:
        _, _, data = _open_survey_and_get_data(url, sess=sess)
        if data.get("_not_in_course"):
            return {
                "status": "not_in_course",
                "status_label": "Không có đợt đánh giá",
                "question_count": 0,
            }
        is_expired = bool(data.get("IsExpired"))
        is_voted = bool(data.get("IsVoted"))
        is_editable = bool(data.get("IsEditable"))

        q_count = 0
        for rt in data.get("RatingTemplates") or []:
            for q in rt.get("QuestionDTOs") or []:
                if not q.get("IsParentQuestion"):
                    q_count += 1

        if is_expired:
            return {"status": "expired", "status_label": "Hết hạn", "question_count": q_count}
        if is_voted and not is_editable:
            return {"status": "voted", "status_label": "Đã đánh giá", "question_count": q_count}
        return {"status": "pending", "status_label": "Chưa đánh giá", "question_count": q_count}
    except Exception as exc:
        return {"status": "error", "status_label": f"Lỗi: {exc}", "question_count": 0}


def _pick_rating_answer(answers: list, mode: str) -> dict:
    if not answers:
        return {}
    if mode == "high" and len(answers) >= 2:
        return answers[-2]
    if mode == "random_4_5" and len(answers) >= 2:
        return random.choice([answers[-2], answers[-1]])
    return answers[-1]


def _fill_survey_answers(data: dict, mode: str, custom_comment: str) -> int:
    answered_count = 0
    for rt in data.get("RatingTemplates") or []:
        is_table = bool(rt.get("IsTable"))
        for q in rt.get("QuestionDTOs") or []:
            q_id = q.get("Id")
            q_type = q.get("Type")
            answers = q.get("AnswerDTOs") or []

            if is_table:
                if not q.get("IsParentQuestion") and q_type == 1 and answers:
                    chosen = _pick_rating_answer(answers, mode)
                    q["RadioAnswerValue"] = f"{q_id}_{chosen['Id']}"
                    answered_count += 1
            else:
                if q.get("IsChildQuestionVisible") is False:
                    continue

                if q_type == 1 and answers:
                    no_opinion = None
                    comment_opt = None
                    for a in answers:
                        name = str(a.get("Name") or "")
                        if (
                            ("Không ý kiến" in name or "Không có ý kiến góp ý" in name)
                            and "Nếu SV không điền nội dung" not in name
                        ):
                            no_opinion = a
                        if a.get("TextAnswerType") and a.get("TextAnswerType") != 0:
                            comment_opt = a

                    if custom_comment.strip() and comment_opt is not None:
                        q["RadioAnswerValue"] = f"{q_id}_{comment_opt['Id']}"
                        comment_opt["TextAnswer"] = custom_comment.strip()
                        answered_count += 1
                    elif no_opinion is not None:
                        q["RadioAnswerValue"] = f"{q_id}_{no_opinion['Id']}"
                        answered_count += 1
                    else:
                        chosen = _pick_rating_answer(answers, mode)
                        q["RadioAnswerValue"] = f"{q_id}_{chosen['Id']}"
                        answered_count += 1

                elif q_type == 2 and answers:
                    picked = next(
                        (
                            a
                            for a in answers
                            if (
                                "Không ý kiến" in str(a.get("Name") or "")
                                or "Không có ý kiến góp ý" in str(a.get("Name") or "")
                            )
                            and "Nếu SV không điền nội dung" not in str(a.get("Name") or "")
                        ),
                        answers[-1],
                    )
                    picked["IsChoosen"] = True
                    answered_count += 1

                elif q_type == 4 and answers:
                    for a in answers:
                        a["TextAnswer"] = custom_comment.strip() or "Không có ý kiến"
                    answered_count += 1

                elif q_type == 5:
                    for cq in q.get("ChildQuestions") or []:
                        cq_answers = cq.get("AnswerDTOs") or []
                        if cq_answers:
                            chosen = _pick_rating_answer(cq_answers, mode)
                            cq["RadioAnswerValue"] = f"{cq['Id']}_{chosen['Id']}"
                            answered_count += 1

                elif q_type == 6 and answers:
                    chosen = _pick_rating_answer(answers, mode)
                    q["ChoosenAnswer"] = chosen["Id"]
                    answered_count += 1
    return answered_count


def evaluate_survey(
    url: str,
    mode: str = "max",
    custom_comment: str = "",
    sess: requests.Session | None = None,
) -> dict:
    """
    Fill, submit, and post-verify a VLU survey via VoteIndex.aspx/SendAnswer.
    Accepts an optional shared Keep-Alive session (cookies cleared per call) so batch
    runs reuse a single TLS socket without triggering VLU server race conditions.
    """
    if sess is None:
        sess = _build_session()
    last_err = "Không xác nhận được trạng thái đã lưu trên VLU."

    for _attempt in range(3):
        sess.cookies.clear()
        _, params, data = _open_survey_and_get_data(url, sess=sess)
        if data.get("_not_in_course"):
            return {"ok": False, "status": "not_in_course", "message": "Không có đợt đánh giá."}

        if data.get("IsExpired"):
            return {"ok": False, "status": "expired", "message": "Đợt đánh giá đã hết hạn."}

        if data.get("IsVoted") and not data.get("IsEditable"):
            return {
                "ok": True,
                "status": "voted",
                "already_voted": True,
                "message": "Đã đánh giá trước đó (tự động bỏ qua).",
            }

        answered_count = _fill_survey_answers(data, mode, custom_comment)
        base_aspx = url.split("?")[0]
        send_payload = {
            "answerObject": json.dumps(data, ensure_ascii=False),
            "informationContent": "{}",
            "captchaText": "",
            "classId": params.get("classId", "1"),
            "sid": params.get("SID", ""),
            "ProfessorID": params.get("ProfessorID", ""),
        }
        r_send = sess.post(
            f"{base_aspx}/SendAnswer",
            json=send_payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=25,
        )
        if r_send.status_code != 200:
            last_err = f"Lỗi gửi đánh giá (HTTP {r_send.status_code})."
            time.sleep(0.3)
            continue

        result_d = r_send.json().get("d")
        if result_d != "OK":
            last_err = f"Máy chủ trả về: {result_d}"
            time.sleep(0.3)
            continue

        sess.cookies.clear()
        verify_status = inspect_survey_status(url, sess=sess)
        if verify_status.get("status") == "voted":
            return {
                "ok": True,
                "status": "voted",
                "message": f"Khảo sát thành công ({answered_count} câu hỏi).",
                "answered_count": answered_count,
            }
        last_err = "Máy chủ báo OK nhưng chưa lưu được phiếu, đang thử lại..."
        time.sleep(0.4)

    return {
        "ok": False,
        "status": "error",
        "message": last_err,
    }


def stream_batch_evaluate(
    items: list[dict], mode: str = "max", custom_comment: str = ""
) -> Iterator[str]:
    """
    Sequentially evaluate a batch of surveys over ONE shared Keep-Alive TLS session,
    streaming NDJSON events after each survey completes.
    """
    sess = _build_session()
    for item in items:
        idx = item.get("idx")
        url = str(item.get("url", "")).strip()
        if not url.startswith("https://survey.vlu.edu.vn/"):
            yield json.dumps(
                {"event": "result", "idx": idx, "ok": False, "status": "error", "message": "URL không hợp lệ."},
                ensure_ascii=False,
            ) + "\n"
            continue

        yield json.dumps({"event": "start", "idx": idx}, ensure_ascii=False) + "\n"
        try:
            res = evaluate_survey(url, mode=mode, custom_comment=custom_comment, sess=sess)
            yield json.dumps({"event": "result", "idx": idx, **res}, ensure_ascii=False) + "\n"
        except Exception as exc:
            yield json.dumps(
                {"event": "result", "idx": idx, "ok": False, "status": "error", "message": f"Lỗi: {exc}"},
                ensure_ascii=False,
            ) + "\n"


def stream_batch_status(items: list[dict]) -> Iterator[str]:
    """Sequentially check status of a batch of surveys over ONE shared Keep-Alive TLS session."""
    sess = _build_session()
    for item in items:
        idx = item.get("idx")
        url = str(item.get("url", "")).strip()
        if not url.startswith("https://survey.vlu.edu.vn/"):
            yield json.dumps(
                {"event": "result", "idx": idx, "ok": False, "status": "error", "status_label": "URL không hợp lệ"},
                ensure_ascii=False,
            ) + "\n"
            continue

        yield json.dumps({"event": "start", "idx": idx}, ensure_ascii=False) + "\n"
        sess.cookies.clear()
        info = inspect_survey_status(url, sess=sess)
        yield json.dumps({"event": "result", "idx": idx, "ok": True, **info}, ensure_ascii=False) + "\n"

import html
import json
import random
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import requests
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


class VLUClient:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.verify = False
        self.session.headers.update({"User-Agent": USER_AGENT})
        self.student_id = ""
        self.student_name = ""

    def login(self, username: str, password: str) -> dict:
        username = username.strip()
        if not username or not password:
            raise VLUError("Vui lòng nhập đầy đủ Mã sinh viên và Mật khẩu.")

        try:
            self.session.get(f"{VLU_BASE}/Login", timeout=20)
            resp = self.session.post(
                f"{VLU_BASE}/Login",
                data={"txtTaiKhoan": username, "txtMatKhau": password},
                timeout=20,
                allow_redirects=True,
            )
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

    def scan_surveys(self) -> dict:
        """Scan /Home/Marks -> /Home/ShowMark -> /Home/ShowMarkDetailToType -> /Home/HienFormKhaoSat."""
        marks_resp = self.session.get(f"{VLU_BASE}/Home/Marks", timeout=20)
        if "/Login" in marks_resp.url:
            raise VLUError("Phiên đăng nhập đã hết hạn.")

        # Extract student name if not yet found
        if self.student_name == self.student_id:
            name_match = re.search(rf"{re.escape(self.student_id)}\s*\|\s*([^<]+)", marks_resp.text)
            if name_match:
                self.student_name = html.unescape(name_match.group(1)).strip()

        # Extract study programs from #ddlStudyProgram
        prog_select = re.search(
            r'<select[^>]*id="ddlStudyProgram"[^>]*>(.*?)</select>',
            marks_resp.text,
            re.S | re.I,
        )
        programs = []
        if prog_select:
            for m in re.finditer(r'<option[^>]*value="([^"]+)"[^>]*>(.*?)</option>', prog_select.group(1), re.S | re.I):
                programs.append({
                    "id": html.unescape(m.group(1)).strip(),
                    "name": html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(),
                })

        surveys = []
        seen_keys = set()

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

            # 1) Direct HienFormKhaoSat tokens inside ShowMark
            direct_tokens = re.findall(r"HienFormKhaoSat\('([^']+)'\)", sm_html)
            for tok in direct_tokens:
                self._collect_from_form_token(tok, prog["name"], "", surveys, seen_keys)

            # 2) Nested ShowMarkDetailLoai(curid, stid) calls inside ShowMark
            detail_calls = re.findall(r"ShowMarkDetailLoai\('([^']+)','([^']*)'\)", sm_html)
            for curid, stid in detail_calls:
                stid = stid or self.student_id
                det_resp = self.session.get(
                    f"{VLU_BASE}/Home/ShowMarkDetailToType/{curid}",
                    params={"StudentID": stid},
                    timeout=20,
                )
                det_html = det_resp.text
                tokens = re.findall(r"HienFormKhaoSat\('([^']+)'\)", det_html)
                for tok in tokens:
                    self._collect_from_form_token(tok, prog["name"], curid, surveys, seen_keys)

                # Also catch any direct survey.vlu.edu.vn links in detail popup
                self._collect_direct_links(det_html, prog["name"], curid, surveys, seen_keys)

            # 3) Direct survey.vlu.edu.vn links in ShowMark itself
            self._collect_direct_links(sm_html, prog["name"], "", surveys, seen_keys)

        # Check live voted/expired status on survey.vlu.edu.vn in parallel
        if surveys:
            with ThreadPoolExecutor(max_workers=6) as pool:
                statuses = list(pool.map(lambda s: inspect_survey_status(s["url"]), surveys))
            for item, status_info in zip(surveys, statuses):
                item.update(status_info)

        return {
            "student_id": self.student_id,
            "student_name": self.student_name,
            "programs": programs,
            "surveys": surveys,
        }

    def _collect_from_form_token(
        self, token: str, program_name: str, course_ref: str, surveys: list, seen_keys: set
    ) -> None:
        # Must concatenate raw token as in online.vlu.edu.vn/Scripts/function.js
        resp = self.session.get(f"{VLU_BASE}/Home/HienFormKhaoSat?ID={token}", timeout=20)
        form_html = resp.text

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

    def _collect_direct_links(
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


def _open_survey_and_get_data(url: str) -> tuple[requests.Session, dict, dict]:
    params = parse_survey_url(url)
    sess = requests.Session()
    sess.verify = False
    sess.headers.update({"User-Agent": USER_AGENT})

    # Step 1: GET VoteIndex.aspx to authenticate & establish ASP.NET_SessionId
    r_get = sess.get(url, timeout=20)
    if r_get.status_code != 200:
        raise VLUError(f"Không thể mở trang khảo sát (HTTP {r_get.status_code}).")

    # Step 2: POST VoteIndex.aspx/GetData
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


def inspect_survey_status(url: str) -> dict:
    try:
        _, _, data = _open_survey_and_get_data(url)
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
    """
    Choose a rating answer based on mode:
    - 'max' (default, matches DanhGia extension): last option (5 - Hoàn toàn đồng ý / Hoàn toàn hài lòng)
    - 'high': second-to-last option (4 - Đồng ý / Hài lòng)
    - 'random_4_5': randomly pick between 4 and 5
    """
    if not answers:
        return {}
    if mode == "high" and len(answers) >= 2:
        return answers[-2]
    if mode == "random_4_5" and len(answers) >= 2:
        return random.choice([answers[-2], answers[-1]])
    return answers[-1]


def evaluate_survey(url: str, mode: str = "max", custom_comment: str = "") -> dict:
    """
    Automatically fill and submit a VLU survey via VoteIndex.aspx/SendAnswer,
    mirroring C:\\MyProgram\\Extensions\\DanhGia\\content.js.
    """
    sess, params, data = _open_survey_and_get_data(url)
    if data.get("_not_in_course"):
        return {"ok": False, "status": "not_in_course", "message": "Không có đợt đánh giá."}

    if data.get("IsExpired"):
        return {"ok": False, "status": "expired", "message": "Đợt đánh giá đã hết hạn."}

    if data.get("IsVoted") and not data.get("IsEditable"):
        return {"ok": True, "status": "voted", "message": "Đã đánh giá trước đó."}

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
                    # Match DanhGia extension: prefer "Không ý kiến" / "Không có ý kiến góp ý"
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
                    # Checkbox: pick "Không ý kiến" if present, else last
                    picked = next(
                        (
                            a for a in answers
                            if ("Không ý kiến" in str(a.get("Name") or "") or "Không có ý kiến góp ý" in str(a.get("Name") or ""))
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
        return {
            "ok": False,
            "status": "error",
            "message": f"Lỗi gửi đánh giá (HTTP {r_send.status_code}).",
        }

    result_d = r_send.json().get("d")
    if result_d == "OK":
        return {
            "ok": True,
            "status": "voted",
            "message": f"Khảo sát thành công ({answered_count} câu hỏi).",
            "answered_count": answered_count,
        }
    return {
        "ok": False,
        "status": "error",
        "message": f"Máy chủ trả về: {result_d}",
    }

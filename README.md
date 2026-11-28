# VLU Auto Survey

Web app hỗ trợ sinh viên Trường Đại học Văn Lang (`online.vlu.edu.vn`) tự động kiểm tra các môn học yêu cầu khảo sát trên `/Home/Marks` và tự động điền + gửi đánh giá trên `survey.vlu.edu.vn`.

## Cách chạy

Yêu cầu: Python 3 + thư viện `requests` (đã có sẵn trên máy).

```powershell
cd C:\Users\Thuan\.gemini\antigravity\scratch\vlu-auto-survey
python app.py
```

Sau đó mở trình duyệt tại: `http://127.0.0.1:5050`

## Cơ chế hoạt động

1. Đăng nhập `POST https://online.vlu.edu.vn/Login` với `txtTaiKhoan` & `txtMatKhau`.
2. Quét danh sách chương trình đào tạo tại `/Home/Marks`, gọi `/Home/ShowMark`, theo dõi các nút `ShowMarkDetailLoai` (`/Home/ShowMarkDetailToType`) và `HienFormKhaoSat` (`/Home/HienFormKhaoSat?ID=...`) để lấy toàn bộ đường dẫn `survey.vlu.edu.vn`.
3. Kiểm tra trạng thái trực tiếp (`IsVoted`, `IsExpired`) qua `VoteIndex.aspx/GetData`.
4. Khi người dùng bấm **Đánh giá** hoặc **Tự động đánh giá tất cả**, backend tự điền các câu hỏi giống extension `DanhGia` (mặc định mức 5: *Hoàn toàn đồng ý / Hoàn toàn hài lòng* và *Không ý kiến / Không có ý kiến góp ý*) rồi gửi qua `VoteIndex.aspx/SendAnswer`.

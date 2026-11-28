# VLU Auto Survey

Web app hỗ trợ sinh viên Trường Đại học Văn Lang (`online.vlu.edu.vn`) tự động kiểm tra các môn học yêu cầu khảo sát trên `/Home/Marks` và tự động điền + gửi đánh giá trên `survey.vlu.edu.vn`.

## Deploy lên Vercel

1. Import repo này trên [Vercel](https://vercel.com/new) với **Application Preset: Python** (tự nhận `app.py` + `requirements.txt`).
2. Bấm **Deploy**.

## Chạy local

```powershell
pip install -r requirements.txt
python app.py
```

Sau đó mở trình duyệt tại: `http://127.0.0.1:5050`

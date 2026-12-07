# 🛺 BKK Trip Weaver

แอป NLP ที่อ่านความต้องการเที่ยวจากข้อความภาษาธรรมชาติ (ไทย/อังกฤษ) แล้วใช้ Google Gemini สร้าง

1. **ตารางความชอบที่ AI ตีความได้** พร้อมหลักฐานที่ยกมาจากข้อความของผู้ใช้ (information extraction)
2. **แผนเที่ยวกรุงเทพฯ รายชั่วโมง** แยกแท็บตามวัน มีวิธีเดินทาง (BTS/MRT/เรือ) เวลาเดินทาง ค่าใช้จ่าย และทิป (constrained generation)
3. **ตารางประโยคภาษาไทยเอาตัวรอด** ที่เข้ากับจุดแวะในทริปนั้น มีคำอ่านและคำแปล (contextual translation)

ผลลัพธ์ทั้งหมดแสดงด้วย pandas DataFrame และดาวน์โหลดเป็น CSV/Excel ได้
ผู้ใช้อัปโหลด CSV/Excel รายชื่อสถานที่ที่อยากไปแน่ ๆ ได้ด้วย (ดูตัวอย่างใน `sample_places.csv`)

## รันในเครื่อง

```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # แล้วใส่ API key
streamlit run app.py
```

ขอ API key ได้ที่ https://aistudio.google.com/apikey

## Deploy บน Streamlit Community Cloud

1. Push โค้ดขึ้น GitHub (ไฟล์ `secrets.toml` ถูก `.gitignore` ไว้แล้ว)
2. ไปที่ https://share.streamlit.io → **Create app** → เลือก repo, branch `main`, ไฟล์ `app.py`
3. **Advanced settings → Secrets** วาง:
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
4. กด Deploy

จัดทำโดย: _จิรภัทร พุฒิไพสิฐ (6940037122)_

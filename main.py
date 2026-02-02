import os
import requests
import textwrap
import uvicorn
import time
import random
import shutil # Untuk save file upload
import google.generativeai as genai
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# 🔑 API KEY
GEMINI_API_KEY = "AIzaSyBqr5WmSkSXEmhJBgwe9yWsAtwAfDVavYY" 
PEXELS_API_KEY = "pFR0uMSq3iYvCNK8YzkokCJps4JyuSiSEQxcnlENvkkvzrkZpXVWeW2G" 
# ==========================================

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-flash-latest') 

app = FastAPI()
os.makedirs("hasil_gambar", exist_ok=True)
app.mount("/static", StaticFiles(directory="hasil_gambar"), name="static")

# Model Data untuk request biasa
class QuoteRequest(BaseModel):
    topik: str
    penulis: str = "Moodly AI"
    filter_mood: str = "dark"

# --- FUNGSI UTAMA: GEN QUOTE ---
def get_ai_quote(topik):
    try:
        prompt = f"""
        Buatkan 1 kutipan sajak (quote) tentang: '{topik}'.
        ATURAN: Panjang 2-3 kalimat (20-30 kata). Gaya puitis/storytelling.
        Bahasa Indonesia. Jangan pakai kata 'estetik'.
        """
        response = model.generate_content(prompt)
        text = response.text.strip().replace('"', '').replace('*', '')
        if " the " in text.lower(): return "Biarkan waktu menjawab semua tanya."
        return text
    except:
        return "Hidup adalah seni menggambar tanpa penghapus."

# --- FUNGSI VISUAL (PEXELS) ---
def get_visual_search_query(topik):
    try:
        prompt = f"Topic: '{topik}'. Describe ONE aesthetic object/scene. Output 2-3 English words."
        response = model.generate_content(prompt)
        return response.text.strip().replace('"', '').replace('\n', ' ')
    except: return topik

# --- FUNGSI INTI: PROSES GAMBAR (Core Logic) ---
# Fungsi ini menerima OBJECT GAMBAR (PIL Image), bukan URL lagi.
# Supaya bisa dipakai untuk gambar Download maupun gambar Upload.
def process_image_object(img, text, penulis, filter_mood):
    try:
        img = img.convert("RGB")
        draw = ImageDraw.Draw(img)
        w, h = img.size
        
        # 1. Filter Warna
        if filter_mood == "sunset": overlay_color = (80, 20, 0, 100)
        elif filter_mood == "blue": overlay_color = (0, 20, 60, 110)
        else: overlay_color = (0, 0, 0, 100)

        overlay = Image.new('RGBA', img.size, overlay_color)
        img.paste(overlay, (0,0), overlay)
        
        # 2. Font
        try:
            font_size = int(w / 18)
            font = ImageFont.truetype("font_keren.ttf", font_size)
        except: font = ImageFont.load_default()
        
        try: font_foot = ImageFont.truetype("arial.ttf", int(w / 35))
        except: font_foot = ImageFont.load_default()

        # 3. Text Wrapping & Drawing
        lines = textwrap.wrap(text, width=26)
        total_h = 0
        spacing = 15
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            total_h += (bbox[3] - bbox[1]) + spacing
            
        current_y = (h - total_h) / 2 - 60
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            x = (w - (bbox[2] - bbox[0])) / 2
            draw.text((x+2, current_y+2), line, font=font, fill=(10,10,10))
            draw.text((x, current_y), line, font=font, fill=(255,250,240))
            current_y += (bbox[3] - bbox[1]) + spacing

        # 4. Footer
        line_w = w / 4
        lx = (w - line_w) / 2
        ly = current_y + 40
        draw.line([(lx, ly), (lx + line_w, ly)], fill="white", width=2)
        
        ftext = f"Karya: {penulis}"
        bbox_f = draw.textbbox((0, 0), ftext, font=font_foot)
        fx = (w - (bbox_f[2] - bbox_f[0])) / 2
        draw.text((fx, ly + 15), ftext, font=font_foot, fill=(200,200,200))

        # 5. Save
        ts = int(time.time())
        fname = f"hasil_{ts}.jpg"
        img.save(os.path.join("hasil_gambar", fname))
        return fname
    except Exception as e:
        print(f"❌ Error Process: {e}")
        return None

# === ENDPOINT 1: MODE OTOMATIS (PEXELS) ===
@app.post("/generate")
async def main_generator(req: QuoteRequest):
    # Cari Gambar Pexels
    bg_url = "https://images.pexels.com/photos/1629236/pexels-photo-1629236.jpeg"
    try:
        visual = get_visual_search_query(req.topik)
        url = f"https://api.pexels.com/v1/search?query={visual}&per_page=1&orientation=portrait"
        resp = requests.get(url, headers={"Authorization": PEXELS_API_KEY})
        data = resp.json()
        if 'photos' in data and len(data['photos']) > 0:
            bg_url = data['photos'][0]['src']['large2x']
    except: pass

    # Download jadi object gambar
    img_data = requests.get(bg_url).content
    with open("temp_down.jpg", "wb") as f: f.write(img_data)
    img_obj = Image.open("temp_down.jpg")

    quote = get_ai_quote(req.topik)
    filename = process_image_object(img_obj, quote, req.penulis, req.filter_mood)
    
    if filename:
        return {"status": "success", "quote": quote, "url": f"http://127.0.0.1:8000/static/{filename}"}
    return {"status": "error"}

# === ENDPOINT 2: MODE MANUAL (UPLOAD) ===
@app.post("/generate-upload")
async def upload_generator(
    file: UploadFile = File(...),
    topik: str = Form(...),
    penulis: str = Form(...),
    filter_mood: str = Form(...)
):
    try:
        # 1. Terima File Upload
        with open("temp_upload.jpg", "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # 2. Buka sebagai Gambar
        img_obj = Image.open("temp_upload.jpg")
        
        # 3. Generate Quote
        quote = get_ai_quote(topik)
        
        # 4. Proses (Overlay + Teks)
        filename = process_image_object(img_obj, quote, penulis, filter_mood)
        
        if filename:
            return {"status": "success", "quote": quote, "url": f"http://127.0.0.1:8000/static/{filename}"}
        return {"status": "error"}
        
    except Exception as e:
        return {"status": "error", "message": str(e)}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
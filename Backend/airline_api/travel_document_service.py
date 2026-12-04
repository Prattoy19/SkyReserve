"""Demo visa OCR evaluation and signed electronic boarding-pass helpers."""
import base64
import hashlib
import hmac
import io
import re
from datetime import date, datetime, timezone

import fitz
import pytesseract
import qrcode
from PIL import Image
from qrcode.image.svg import SvgPathImage

AIRPORT_COUNTRIES = {
 "KHI": ("Pakistan", ("PAKISTAN","PAK")),
 "JFK": ("United States", ("UNITED STATES OF AMERICA","UNITED STATES","USA","U.S.A.","US")),
 "DXB": ("United Arab Emirates", ("UNITED ARAB EMIRATES","UAE","EMIRATES")),
 "LHR": ("United Kingdom", ("UNITED KINGDOM","GREAT BRITAIN","BRITAIN","UK","U.K.")),
 "HKG": ("Hong Kong", ("HONG KONG","HONGKONG")),
 "SIN": ("Singapore", ("SINGAPORE","SGP")),
}
_DATE_TOKEN=r"(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}\s+[A-Z]{3,9}\s+\d{4}|[A-Z]{3,9}\s+\d{1,2},?\s+\d{4})"

def _parse_date(value):
 value=re.sub(r"\s+"," ",value.strip().upper().replace(","," "))
 for fmt in ("%Y-%m-%d","%Y/%m/%d","%Y.%m.%d","%d/%m/%Y","%d-%m-%Y","%d.%m.%Y","%m/%d/%Y","%m-%d-%Y","%m.%d.%Y","%d/%m/%y","%d-%m-%y","%d.%m.%y","%d %b %Y","%d %B %Y","%b %d %Y","%B %d %Y"):
  try: return datetime.strptime(value,fmt).date()
  except ValueError: pass
 return None

def extract_labeled_date(text,labels):
 upper=re.sub(r"\s+"," ",text.upper())
 for label in labels:
  match=re.search(r"(?:^|[^A-Z])"+label+r"\s*[:#-]?\s*("+_DATE_TOKEN+r")",upper)
  if match:
   parsed=_parse_date(match.group(1))
   if parsed: return parsed
 return None

def evaluate_visa_text(text,destination_airport,departure_datetime):
 country,aliases=AIRPORT_COUNTRIES.get(str(destination_airport).upper(),(None,()))
 if not country:
  return {"status":"review_required","target_country":"Unknown","detected_country":None,"valid_from":None,"valid_until":None,"notes":"Destination airport is not mapped for the demo checker."}
 expiry=extract_labeled_date(text,(r"EXPIRY DATE",r"DATE OF EXPIRY",r"EXPIRATION DATE",r"DATE OF EXPIRATION",r"VALID UNTIL",r"VALID THRU",r"VALID THROUGH",r"VALID TO",r"EXPIRES"))
 valid_from=extract_labeled_date(text,(r"VALID FROM",r"NOT BEFORE",r"VALIDITY FROM"))
 lines=[re.sub(r"\s+"," ",line.upper()).strip() for line in text.splitlines() if line.strip()]
 destination_text=""
 labels=("COUNTRY OF DESTINATION","DESTINATION COUNTRY","DESTINATION","VALID FOR","TERRITORY","COUNTRY OF VISIT")
 for index,line in enumerate(lines):
  label=next((item for item in labels if item in line),None)
  if label:
   destination_text=line.split(label,1)[1].strip(" :#-")
   if not destination_text and index+1<len(lines): destination_text=lines[index+1]
   break
 target_found=bool(destination_text) and any(re.search(r"\b"+re.escape(alias)+r"\b",destination_text) for alias in aliases)
 countries=[]
 for _,(name,names) in AIRPORT_COUNTRIES.items():
  if destination_text and any(re.search(r"\b"+re.escape(alias)+r"\b",destination_text) for alias in names) and name not in countries: countries.append(name)
 detected=country if target_found else (countries[0] if countries else None)
 dep=departure_datetime.date() if isinstance(departure_datetime,datetime) else departure_datetime
 if not expiry:
  return {"status":"review_required","target_country":country,"detected_country":detected,"valid_from":valid_from,"valid_until":None,"notes":"Could not confidently read a labeled visa expiry date; manual review is needed."}
 if valid_from and dep<valid_from:
  return {"status":"not_yet_valid","target_country":country,"detected_country":detected,"valid_from":valid_from,"valid_until":expiry,"notes":"Departure is before the detected visa validity start date."}
 if dep>expiry:
  return {"status":"expired","target_country":country,"detected_country":detected,"valid_from":valid_from,"valid_until":expiry,"notes":"Visa expiry date is before scheduled departure."}
 if not target_found:
  if detected:
   return {"status":"destination_mismatch","target_country":country,"detected_country":detected,"valid_from":valid_from,"valid_until":expiry,"notes":"Detected visa country does not match ticket destination."}
  return {"status":"review_required","target_country":country,"detected_country":None,"valid_from":valid_from,"valid_until":expiry,"notes":"Could not confidently identify visa destination; manual review is needed."}
 return {"status":"valid","target_country":country,"detected_country":detected,"valid_from":valid_from,"valid_until":expiry,"notes":"OCR found a matching destination and validity date covering departure. This is not official immigration approval."}

def extract_visa_text(raw,file_kind):
 if file_kind=="pdf":
  doc=fitz.open(stream=raw,filetype="pdf")
  if not 1<=doc.page_count<=3: raise ValueError("Visa PDF must contain 1 to 3 pages.")
  chunks=[]
  for page in doc:
   text=page.get_text("text") or ""
   if len(text.strip())<25:
    pix=page.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
    image=Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    if image.width*image.height>20_000_000: raise ValueError("PDF page image is too large.")
    text+="\n"+pytesseract.image_to_string(image,config="--psm 6")
   chunks.append(text)
  return "\n".join(chunks)
 image=Image.open(io.BytesIO(raw)); image.verify()
 image=Image.open(io.BytesIO(raw)).convert("RGB")
 if image.width<100 or image.height<100 or image.width*image.height>20_000_000: raise ValueError("Visa image dimensions are outside the supported range.")
 return pytesseract.image_to_string(image,config="--psm 6")

def boarding_pass_token(ticket_id,issued_at,secret):
 issued=int(issued_at.replace(tzinfo=issued_at.tzinfo or timezone.utc).timestamp()) if isinstance(issued_at,datetime) else int(issued_at)
 payload=f"{int(ticket_id)}.{issued}"
 sig=hmac.new(str(secret).encode(),payload.encode("ascii"),hashlib.sha256).hexdigest()
 return payload+"."+sig

def verify_boarding_pass_token(token,secret):
 parts=str(token).split(".")
 if len(parts)!=3 or not parts[0].isdigit() or not parts[1].isdigit(): return None
 payload=parts[0]+"."+parts[1]
 expected=hmac.new(str(secret).encode(),payload.encode("ascii"),hashlib.sha256).hexdigest()
 if not hmac.compare_digest(expected,parts[2]): return None
 return int(parts[0]),int(parts[1])

def boarding_pass_qr_data_uri(token,base_url=None):
 qr=qrcode.QRCode(version=None,error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=5,border=2)
 qr.add_data((str(base_url).rstrip("/")+"/api/boarding-passes/verify/"+token) if base_url else "SKYRESERVE:BOARDING_PASS:"+token); qr.make(fit=True)
 image=qr.make_image(image_factory=SvgPathImage); stream=io.BytesIO(); image.save(stream)
 return "data:image/svg+xml;base64,"+base64.b64encode(stream.getvalue()).decode("ascii")

def issue_boarding_passes(conn,booking_id):
 with conn.cursor() as cur:
  cur.execute("""INSERT INTO electronic_boarding_pass(ticket_id,booking_id)
   SELECT ticket_id,booking_id FROM ticket WHERE booking_id=%s AND status IN ('booked','checked_in')
   ON CONFLICT(ticket_id) DO NOTHING""",(booking_id,))
 return True

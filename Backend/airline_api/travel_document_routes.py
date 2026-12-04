"""Authenticated visa demo screening and electronic boarding-pass APIs."""
import hashlib
import pytesseract
from flask import g,jsonify,request
from . import db
from .travel_document_service import AIRPORT_COUNTRIES,boarding_pass_qr_data_uri,boarding_pass_token,evaluate_visa_text,extract_visa_text,verify_boarding_pass_token

MAX_UPLOAD=5*1024*1024
SIGNATURES={"pdf":b"%PDF-","png":b"\x89PNG\r\n\x1a\n","jpg":b"\xff\xd8\xff"}

def register_travel_document_routes(app,auth_required,ApiError):
 @app.post("/api/bookings/<string:reference>/visa")
 @auth_required()
 def check_booking_visa(reference):
  if request.content_length and request.content_length>MAX_UPLOAD+64*1024: raise ApiError("Visa file must be 5 MB or smaller.",413)
  upload=request.files.get("visa_document")
  if not upload or not upload.filename: raise ApiError("Choose a visa PDF, JPG, or PNG file.",400)
  name=upload.filename.lower()
  kind="pdf" if name.endswith(".pdf") else "jpg" if name.endswith((".jpg",".jpeg")) else "png" if name.endswith(".png") else None
  if not kind: raise ApiError("Only PDF, JPG, and PNG visa documents are accepted.",415)
  raw=upload.read(MAX_UPLOAD+1)
  if not raw or len(raw)>MAX_UPLOAD: raise ApiError("Visa file must be non-empty and 5 MB or smaller.",413)
  if not raw.startswith(SIGNATURES[kind]): raise ApiError("Uploaded file signature does not match its type.",415)
  with db.get_db as conn:
   booking=db.fetch_one(conn,"""SELECT b.booking_id,b.status,t.ticket_id,f.arrival_airport,f.scheduled_departure
    FROM booking b JOIN ticket t ON t.booking_id=b.booking_id JOIN flight f ON f.flight_id=t.flight_id
    WHERE b.booking_reference=%s AND b.created_by_user_id=%s AND t.status<>'cancelled'
    FOR UPDATE OF b,t""",(reference,g.current_user["user_id"]))
   if not booking: raise ApiError("Active booking not found.",404)
   if booking["status"]!="confirmed": raise ApiError("Only a confirmed unpaid booking can be checked.",409)
  if app.config.get('TESSERACT_CMD'):
   pytesseract.pytesseract.tesseract_cmd=app.config['TESSERACT_CMD']
  try:
   text=extract_visa_text(raw,kind)
   result=evaluate_visa_text(text,booking["arrival_airport"],booking["scheduled_departure"]) if text.strip() else {
    "status":"review_required","target_country":AIRPORT_COUNTRIES.get(booking["arrival_airport"],("Unknown",))[0],
    "detected_country":None,"valid_from":None,"valid_until":None,"notes":"No readable visa text was found; manual review is needed."}
  except (pytesseract.pytesseract.TesseractNotFoundError,pytesseract.pytesseract.TesseractError):
   result={"status":"review_required","target_country":AIRPORT_COUNTRIES.get(booking["arrival_airport"],("Unknown",))[0],
    "detected_country":None,"valid_from":None,"valid_until":None,"notes":"Local OCR engine is missing; manual review is needed."}
  except (ValueError,OSError,RuntimeError) as exc: raise ApiError(str(exc) or "Could not read the visa file.",400)
  except Exception:
   raise ApiError("The visa file could not be safely processed. Try a clear PDF or image.",400)
  # Upload bytes are processed in memory and discarded; only the result is retained.
  invalid=result["status"] in ("expired","not_yet_valid","destination_mismatch")
  with db.get_db as conn:
   non_demo_payment=db.fetch_one(conn,"SELECT payment_id FROM payment WHERE booking_id=%s AND status='completed' AND payment_method<>'demo' LIMIT 1",(booking["booking_id"],))
   if invalid and non_demo_payment:
    result["status"]="review_required"
    result["notes"]="A completed non-demo payment requires a real payment-provider refund review; the demo cannot safely issue that refund automatically."
    invalid=False
   with conn.cursor() as cur:
    cur.execute("""INSERT INTO visa_verification(booking_id,ticket_id,status,visa_valid_from,visa_valid_until,target_country,detected_country,notes)
     VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
     ON CONFLICT(booking_id) DO UPDATE SET ticket_id=EXCLUDED.ticket_id,status=EXCLUDED.status,
     visa_valid_from=EXCLUDED.visa_valid_from,visa_valid_until=EXCLUDED.visa_valid_until,
     target_country=EXCLUDED.target_country,detected_country=EXCLUDED.detected_country,
     notes=EXCLUDED.notes,checked_at=CURRENT_TIMESTAMP""",
     (booking["booking_id"],booking["ticket_id"],result["status"],result["valid_from"],result["valid_until"],result["target_country"],result["detected_country"],result["notes"][:500]))
    if invalid:
     cur.execute("UPDATE ticket SET status='cancelled' WHERE ticket_id=%s AND status<>'cancelled'",(booking["ticket_id"],))
     cur.execute("UPDATE booking SET status='cancelled' WHERE booking_id=%s",(booking["booking_id"],))
     cur.execute("UPDATE payment SET status='refunded' WHERE booking_id=%s AND status='completed' AND payment_method='demo'",(booking["booking_id"],))
     cur.execute("UPDATE electronic_boarding_pass SET status='revoked' WHERE booking_id=%s",(booking["booking_id"],))
    cur.execute("SELECT COALESCE(SUM(amount),0) FROM payment WHERE booking_id=%s AND status='refunded' AND payment_method='demo'",(booking["booking_id"],))
    refund=cur.fetchone()[0]
  result["booking_status"]="cancelled" if invalid else "confirmed"
  result["auto_cancelled"]=invalid
  result["demo_refund_amount"]=str(refund)
  result["notice"]="Demo-only OCR screening. The uploaded file was not retained. This is not official immigration approval."
  return jsonify(result),200 if result["status"]=="valid" else 202

 @app.post("/api/bookings/<string:reference>/visa-declaration")
 @auth_required()
 def declare_visa_not_required(reference):
  data=request.get_json(silent=True)
  if not isinstance(data,dict) or data.get("visa_not_required") is not True: raise ApiError("Confirm visa_not_required=true.",400)
  with db.get_db as conn:
   booking=db.fetch_one(conn,"""SELECT b.booking_id,b.status,t.ticket_id,f.arrival_airport FROM booking b
    JOIN ticket t ON t.booking_id=b.booking_id JOIN flight f ON f.flight_id=t.flight_id
    WHERE b.booking_reference=%s AND b.created_by_user_id=%s AND t.status<>'cancelled'
    FOR UPDATE OF b,t""",(reference,g.current_user["user_id"]))
   if not booking: raise ApiError("Active booking not found.",404)
   if booking["status"]!="confirmed": raise ApiError("Only a confirmed booking can record this declaration.",409)
   country=AIRPORT_COUNTRIES.get(booking["arrival_airport"],("Unknown",))[0]
   with conn.cursor() as cur:
    cur.execute("""INSERT INTO visa_verification(booking_id,ticket_id,status,target_country,notes)
     VALUES(%s,%s,'exempt',%s,'Customer declared visa not required for this project demo.')
     ON CONFLICT(booking_id) DO UPDATE SET ticket_id=EXCLUDED.ticket_id,status='exempt',
     target_country=EXCLUDED.target_country,detected_country=NULL,visa_valid_from=NULL,visa_valid_until=NULL,
     notes=EXCLUDED.notes,checked_at=CURRENT_TIMESTAMP""",(booking["booking_id"],booking["ticket_id"],country))
  return jsonify({"status":"exempt","notice":"Customer declaration for the demo; not a legal determination."})

 @app.get("/api/bookings/<string:reference>/boarding-passes")
 @auth_required()
 def get_booking_boarding_passes(reference):
  with db.get_db as conn:
   booking=db.fetch_one(conn,"""SELECT b.booking_id,b.booking_reference,b.status,
    EXISTS(SELECT 1 FROM payment p WHERE p.booking_id=b.booking_id AND p.status='completed') AS paid
    FROM booking b WHERE b.booking_reference=%s AND b.created_by_user_id=%s""",(reference,g.current_user["user_id"]))
   if not booking: raise ApiError("Booking not found.",404)
   if booking["status"]!="confirmed" or not booking["paid"]: raise ApiError("Boarding passes are available after payment confirmation.",409)
   verification=db.fetch_one(conn,"SELECT status FROM visa_verification WHERE booking_id=%s",(booking["booking_id"],))
   if verification and verification["status"] not in ("valid","exempt","manual_approved"): raise ApiError("Travel-document check is not cleared. Contact support.",409)
   rows=db.fetch_all(conn,"""SELECT bp.boarding_pass_id,bp.issued_at,bp.status,t.ticket_id,t.status AS ticket_status,
    f.flight_number,f.departure_airport,f.arrival_airport,f.scheduled_departure,f.scheduled_arrival,
    s.seat_number,t.fare_class,p.first_name,p.last_name,am.model_name
    FROM electronic_boarding_pass bp JOIN ticket t ON t.ticket_id=bp.ticket_id
    JOIN flight f ON f.flight_id=t.flight_id JOIN seat s ON s.seat_id=t.seat_id
    JOIN passenger p ON p.passenger_id=t.passenger_id JOIN airplane a ON a.airplane_id=f.airplane_id
    JOIN aircraft_model am ON am.model_id=a.model_id
    WHERE bp.booking_id=%s AND bp.status='active' AND t.status IN ('booked','checked_in')
    ORDER BY bp.boarding_pass_id""",(booking["booking_id"],))
  for row in rows:
   token=boarding_pass_token(row["ticket_id"],row["issued_at"],app.config["APP_SECRET_KEY"])
   row["carrier_name"]="SkyReserve Airlines";row["flight_name"]="SkyReserve Airlines "+row["flight_number"]
   row["qr_data_uri"]=boarding_pass_qr_data_uri(token,request.url_root);row["qr_token"]=token
  return jsonify({"booking_reference":booking["booking_reference"],"boarding_passes":rows})

 @app.get("/api/boarding-passes/verify/<string:token>")
 def verify_boarding_pass(token):
  decoded=verify_boarding_pass_token(token,app.config["APP_SECRET_KEY"])
  if not decoded: raise ApiError("Boarding-pass QR token is invalid.",404)
  ticket_id,issued_epoch=decoded
  with db.get_db as conn:
   row=db.fetch_one(conn,"""SELECT bp.status AS pass_status,bp.issued_at,t.status AS ticket_status,
    f.flight_number,f.departure_airport,f.arrival_airport,f.scheduled_departure,f.scheduled_arrival,
    s.seat_number,b.booking_id,b.status AS booking_status,
    EXISTS(SELECT 1 FROM payment p WHERE p.booking_id=b.booking_id AND p.status='completed') AS paid
    FROM electronic_boarding_pass bp JOIN ticket t ON t.ticket_id=bp.ticket_id
    JOIN flight f ON f.flight_id=t.flight_id JOIN seat s ON s.seat_id=t.seat_id
    JOIN booking b ON b.booking_id=bp.booking_id WHERE bp.ticket_id=%s""",(ticket_id,))
   verification=db.fetch_one(conn,"SELECT status FROM visa_verification WHERE booking_id=%s",(row["booking_id"],)) if row else None
  if not row or int(row["issued_at"].timestamp())!=issued_epoch or row["pass_status"]!="active" or row["ticket_status"] not in ("booked","checked_in") or row["booking_status"]!="confirmed" or not row["paid"]:
   raise ApiError("Boarding pass is revoked, cancelled, or not valid.",404)
  if verification and verification["status"] not in ("valid","exempt"): raise ApiError("Travel-document check is not cleared.",404)
  return jsonify({"valid":True,"flight_number":row["flight_number"],"departure_airport":row["departure_airport"],
   "arrival_airport":row["arrival_airport"],"scheduled_departure":row["scheduled_departure"],
   "scheduled_arrival":row["scheduled_arrival"],"seat_number":row["seat_number"],"status":"valid",
   "notice":"SkyReserve demo boarding pass; not an official airline boarding pass."})

"""Local ML intent classifier for SkyReserve's approved FAQ chatbot.

This is a small supervised text-classification demo, not a generative LLM.
It classifies a question and returns a reviewed answer for that intent.
"""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics.pairwise import cosine_similarity

FAQ = {
 "booking": {
  "answer":"To book: sign in, search your route and date, choose a flight and available seat, select or create a traveler, then create the booking. SkyReserve records a demo payment only; no real money is processed.",
  "examples":[
   "How do I book a flight?","I want to buy an airline ticket","How can I reserve a seat?",
   "Where do I choose my seat?","Can you help me make a booking?","How do I purchase a ticket?",
   "I need to book a trip","What are the steps to reserve a flight?","How to create a reservation?"
  ],
 },
 "payment": {
  "answer":"SkyReserve currently uses simulated payments for this project demonstration. It does not process real card charges. A cancellation may mark a completed demo payment as refunded in the database ledger; that is not a real bank refund.",
  "examples":[
   "How do I pay for my ticket?","Does this charge real money?","Can I use my credit card?",
   "How does demo payment work?","I need a refund","Will my money be returned if cancelled?",
   "Is payment real or simulated?","How are ticket refunds processed?","Can SkyReserve refund my bank?"
  ],
 },
 "baggage": {
  "answer":"SkyReserve does not currently publish an airline-specific baggage allowance. Please check the details provided by your actual airline or contact SkyReserve Customer Support before traveling.",
  "examples":[
   "How much luggage can I take?","What is the baggage allowance?","Can I bring a carry on bag?",
   "How many checked bags are allowed?","What is the luggage weight limit?","Does my ticket include baggage?",
   "Can I take a suitcase?","Tell me the baggage policy"
  ],
 },
 "disruption": {
  "answer":"If an administrator records a delay or cancellation, affected bookings appear under Flight Recovery. The demo searches direct alternatives on the same route, checks available seats in the original fare class, and lets you request a rebooking. Sign in and open Flight Recovery.",
  "examples":[
   "My flight is delayed what should I do?","What happens if my flight is cancelled?",
   "How do I use flight recovery?","Can I rebook after a disruption?","Show me alternative flights",
   "I missed my flight because it was delayed","How does the recovery system work?",
   "Where can I find my cancelled flight options?","Can I change to another flight after cancellation?"
  ],
 },
 "visa": {
  "answer":"The optional demo visa check uses local OCR to read a printed validity date and destination-country text. It can return valid, expired, destination mismatch, or manual review. It is not an official immigration decision and does not replace government or airline document checks. Use only a fictional demo visa, never a real passport or visa in a public demo. If uncertain, contact Support and consult the destination government.",
  "examples":[
   "How does visa verification work?","Can I upload my visa?","Does the system check visa expiry?",
   "Will you compare my visa destination with my ticket?","My visa is expired what happens?",
   "Is this visa check official?","How do I verify a travel document?","What if the visa text cannot be read?",
   "Does SkyReserve check immigration requirements?"
  ],
 },
 "boarding_pass": {
  "answer":"After the simulated payment is confirmed, SkyReserve can issue a demo electronic boarding pass with a QR verification token, flight number, route, departure/arrival times, passenger name and seat. It is a project demo pass, not an official airline boarding pass or airport check-in.",
  "examples":[
   "How do I get my boarding pass?","Where is my electronic ticket?","Can I download a QR boarding pass?",
   "When is the e boarding pass issued?","What details are on the boarding pass?",
   "Can I scan the boarding pass QR code?","Is this an official boarding pass?","Show me my QR pass"
  ],
 },
 "discount": {
  "answer":"The AI Smart Discount feature provides a demonstration discount recommendation from the project model. The offer is optional and the server checks its validity when you book. It is not a real airline fare guarantee.",
  "examples":[
   "How does the AI discount work?","Can I get a cheaper ticket?","Where is my discount offer?",
   "Does the model choose a discount?","How do I apply a discount?","Is the discount guaranteed?",
   "What is the smart discount engine?","Can I decline the AI offer?"
  ],
 },
 "account": {
  "answer":"Use the account controls in the top navigation to sign in or register. If your email needs verification, open the Verify Email tab. For password recovery, use Reset Password.",
  "examples":[
   "I cannot log in","How do I register an account?","I forgot my password",
   "How do I verify my email?","Can I reset my password?","Where is the sign in page?",
   "My account is not working","How can I create a user account?"
  ],
 },
 "schedule": {
  "answer":"Use Flights to search the current demonstration schedule by departure airport, destination and optional date. The schedule is seeded demo data, not a verified real-world airline timetable.",
  "examples":[
   "What flights are available?","How do I search the flight schedule?","What time does my flight depart?",
   "Where can I see arrival time?","Are these real flight schedules?","How can I find flights to Dubai?",
   "Show flights from Karachi","Can I search by travel date?"
  ],
 },
 "support": {
  "answer":"For account-specific or unresolved issues, open Help & Support and submit a support request. The support team can review your details after you sign in.",
  "examples":[
   "I need to contact customer service","How do I submit a support ticket?","Can I talk to a human?",
   "I have a complaint","Where is customer support?","Please connect me to an agent",
   "I have a problem with my booking","How do I ask for help?"
  ],
 },
 "greeting": {
  "answer":"Hello! I am the SkyReserve AI FAQ assistant. Ask me about bookings, demo payments, flight recovery, visa screening, or boarding passes.",
  "examples":["hello","hi there","good morning","good afternoon","hey SkyReserve","hello assistant"]
 },
}
TRAINING_TEXTS=[]
TRAINING_LABELS=[]
for intent,entry in FAQ.items():
 for example in entry["examples"]:
  TRAINING_TEXTS.append(example)
  TRAINING_LABELS.append(intent)

_VECTOR= TfidfVectorizer(ngram_range=(1,2),strip_accents="unicode",sublinear_tf=True,stop_words="english")
_X=_VECTOR.fit_transform(TRAINING_TEXTS)
_MODEL=LogisticRegression(max_iter=500,random_state=17)
_MODEL.fit(_X,TRAINING_LABELS)

_DOMAIN_TERMS={
 "book","booking","reserve","reservation","ticket","flight","seat","payment","pay",
 "charge","refund","money","baggage","luggage","bag","delay","delayed","cancel",
 "cancelled","canceled","rebook","recovery","disruption","visa","passport","expiry",
 "expired","validity","destination","boarding","pass","qr","discount","offer",
 "account","login","signin","password","register","email","support","contact","help",
 "schedule","departure","arrival","airport","travel","traveler","traveller","checkin",
 "check","airline","fare","price","customer","bookingref","reference","refund"
}

def _unresolved(similarity=0.0):
 return {"intent":"unresolved","confidence":round(float(similarity),3),"needs_support":True,
  "answer":"I could not confidently match that question to the SkyReserve help topics. I do not want to guess. Please open Help & Support to submit your question to the team."}

def answer_question(question,threshold=0.28):
 q=re.sub(r"\s+"," ",str(question).strip().lower())
 if q in {"hi","hello","hey","good morning","good afternoon"}:
  intent="greeting";confidence=1.0
 else:
  tokens=set(re.findall(r"[a-z]+",q))
  if not tokens.intersection(_DOMAIN_TERMS):
   return _unresolved()
  query_vector=_VECTOR.transform([q])
  probabilities=_MODEL.predict_proba(query_vector)[0]
  index=int(probabilities.argmax())
  intent=_MODEL.classes_[index]
  confidence=float(probabilities[index])
  # The classifier is paired with nearest-example similarity so common
  # questions with low softmax confidence can still be answered safely.
  similarity=float(cosine_similarity(query_vector,_X).max())
  if similarity<threshold:
   return _unresolved(similarity)
 return {"intent":intent,"confidence":round(confidence,3),"needs_support":intent=="support",
  "answer":FAQ[intent]["answer"]}

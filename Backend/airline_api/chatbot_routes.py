"""Public FAQ endpoint for the local SkyReserve intent classifier."""
from flask import jsonify,request
from .chatbot_service import answer_question

def register_chatbot_routes(app,ApiError,limiter=None):
 limit=limiter.limit("30 per minute") if limiter else (lambda function:function)
 @app.post("/api/chatbot/answer")
 @limit
 def chatbot_answer():
  data=request.get_json(silent=True)
  if not isinstance(data,dict): raise ApiError("Send a JSON object.",400)
  question=data.get("question")
  if not isinstance(question,str): raise ApiError("question must be text.",400)
  question=question.strip()
  if not question or len(question)>400: raise ApiError("Question must contain 1 to 400 characters.",400)
  return jsonify(answer_question(question))

from airline_api.chatbot_service import answer_question

def test_chatbot_classifies_booking_question():
    result = answer_question("How do I book a flight?")
    assert result["intent"] == "booking"
    assert result["needs_support"] is False
    assert "sign in" in result["answer"].lower()

def test_chatbot_classifies_visa_question():
    result = answer_question("Can I upload my visa and check the expiry date?")
    assert result["intent"] == "visa"
    assert "not an official immigration decision" in result["answer"]

def test_chatbot_classifies_boarding_pass_question():
    result = answer_question("How do I get my QR boarding pass?")
    assert result["intent"] == "boarding_pass"
    assert "not an official airline boarding pass" in result["answer"]

def test_chatbot_escalates_low_confidence_question():
    result = answer_question("Tell me a story about a dragon in space")
    assert result["intent"] == "unresolved"
    assert result["needs_support"] is True

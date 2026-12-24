import pytest

from app.ai.questions import is_question


@pytest.mark.parametrize("text", [
    "How does the payment service handle retries?",
    "What is Kubernetes?",
    "Can you explain the difference between REST and GraphQL",  # Whisper sometimes drops the "?"
    "So, could you walk us through the architecture",
    "Explain how caching works in your project.",
    "Tell me about a time you handled a production incident.",
    "What's your experience with Kafka",
    "Why did you choose PostgreSQL over MongoDB",
    "Okay, how would you scale this to a million users",
    "Have you ever worked with Terraform or Pulumi",
    "ఈ ప్రాజెక్ట్ లో మీ పాత్ర ఏమిటి",  # what was your role in this project
    "మీరు ఈ సమస్యను ఎలా పరిష్కరించారు?",  # how did you solve this problem?
    "What do you think about the rollout plan, right?",  # a real question with a tag
])
def test_detects_questions(text):
    assert is_question(text)


@pytest.mark.parametrize("text", [
    "",
    "Thanks everyone for joining.",
    "What I did was move the queue to Redis.",  # starts with "what" but is a statement
    "How we got here is a long story.",
    "Right?",
    "Can you hear me?",
    "Is that clear?",
    "Really?",
    "Why not?",
    "We deployed the service on Kubernetes last week.",
    "Do it after lunch.",
    "I'm going to put this in a round, huh?",  # tag questions: the "?" belongs to the tag
    "I will send the deck tonight, okay?",
    "We moved it to Redis, right?",
])
def test_ignores_statements_and_fillers(text):
    assert not is_question(text)

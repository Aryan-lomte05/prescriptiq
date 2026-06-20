import asyncio
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_webhook_text():
    response = client.post(
        "/api/webhook/whatsapp",
        data={
            "From": "whatsapp:+1234567890",
            "Body": "Hi"
            # No MediaUrl0
        }
    )
    print("Text Status code:", response.status_code)
    print("Text Response text:", response.text)

if __name__ == "__main__":
    test_webhook_text()

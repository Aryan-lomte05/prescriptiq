import asyncio
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_webhook():
    # Simulate a Twilio incoming message with just an image
    response = client.post(
        "/api/webhook/whatsapp",
        data={
            "From": "whatsapp:+1234567890",
            "NumMedia": "1",
            "MediaUrl0": "http://example.com/image.jpg",
            "MediaContentType0": "image/jpeg"
        }
    )
    print("Status code:", response.status_code)
    print("Response text:", response.text)

if __name__ == "__main__":
    test_webhook()

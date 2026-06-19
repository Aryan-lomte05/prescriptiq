import asyncio, aiohttp, time

print("Running Test 5: Concurrent Load")

async def single_resolve(session):
    payload = {
        "medicines": [{"name": "Calpol", "strength": "500mg", "form": "tablet",
                       "frequency": "TDS", "duration": "5 days",
                       "confidence": "high", "illegible": False}],
        "symptoms": ["fever"], "allergy_profile": [], "patient_pincode": "400028"
    }
    try:
        async with session.post("http://localhost:8000/api/resolve", json=payload) as r:
            return await r.json()
    except Exception as e:
        return {"error": str(e)}

async def main():
    start = time.time()
    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(*[single_resolve(session) for _ in range(10)])
        passed = sum(1 for r in results if r.get("results"))
        print(f"Concurrent: {passed}/10 passed in {time.time()-start:.2f} seconds")

asyncio.run(main())

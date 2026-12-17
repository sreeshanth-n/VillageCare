import uvicorn

if __name__ == "__main__":
    print("=" * 75)
    print("VillageCare - Healthcare Assistance Platform for Rural Communities")
    print("=" * 75)
    print("Starting server at: http://localhost:8000")
    print("\nDemonstration Portals:")
    print("  Patient Dashboard:             http://localhost:8000/patient")
    print("  Healthcare Worker Dashboard:   http://localhost:8000/worker")
    print("  Admin Portal:                  http://localhost:8000/admin")
    print("\nDefault Pre-seeded Demo Credentials:")
    print("  Patient:                       patient1 / password123")
    print("  Healthcare Worker:             worker1  / password123")
    print("  Admin:                         admin    / adminpassword123")
    print("=" * 75)
    print("Press CTRL+C to stop the server.\n")
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)

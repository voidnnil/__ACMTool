from app import create_app


def test_hello_world_api():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        }
    )
    client = app.test_client()

    response = client.get("/api/hello")

    assert response.status_code == 200
    assert response.get_json() == {"message": "Hello, World!"}

import unittest

from app.core.security import hash_password, verify_password


class PasswordSecurityTests(unittest.TestCase):
    def test_hash_password_does_not_store_plain_password(self) -> None:
        password = "correct horse battery staple"

        password_hash = hash_password(password)

        self.assertNotEqual(password_hash, password)

    def test_verify_password_accepts_correct_password(self) -> None:
        password = "correct horse battery staple"
        password_hash = hash_password(password)

        self.assertTrue(verify_password(password, password_hash))

    def test_verify_password_rejects_wrong_password(self) -> None:
        password = "correct horse battery staple"
        password_hash = hash_password(password)

        self.assertFalse(verify_password("wrong password", password_hash))


if __name__ == "__main__":
    unittest.main()

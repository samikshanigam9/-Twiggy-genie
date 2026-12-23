"""Isolated unit checks without a server. python tests/test_store.py"""
import sys,tempfile,unittest,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import store
class StoreTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.old=store.DB;store.DB=Path(self.directory.name)/"test.sqlite3";store.init()
        self.user=store.create_user(store.Profile(diet="veg",allergens=["peanut"],city="Bengaluru",budget=500))
        self.uid=self.user["user_id"];self.d=store.search(self.uid,max_price=300)[0]
    def tearDown(self):
        store.DB=self.old;self.directory.cleanup()
    def test_token_lookup(self):
        self.assertEqual(store.user_from_token(self.user["token"])["id"],self.uid)
        self.assertIsNone(store.user_from_token("random"))
    def test_expiry(self):
        store.add(self.uid,self.d["id"]);p=store.preview(self.uid)
        with patch("app.store.time.time",return_value=p["expires_at"]+1):
            with self.assertRaises(store.CommerceError):store.place(self.uid,p["confirmation_id"])
    def test_profile_change_invalidates(self):
        store.add(self.uid,self.d["id"]);p=store.preview(self.uid)
        store.update_profile(self.uid,store.Profile(city="Bengaluru",diet="jain"))
        with self.assertRaises(store.CommerceError):store.place(self.uid,p["confirmation_id"])
    def test_signup_login_password(self):
        u=store.create_user(store.Profile(),name="Test User",email="test@example.invalid",password="longpassword")
        self.assertEqual(store.login("test@example.invalid","longpassword")["user_id"],u["user_id"])
        with self.assertRaises(store.CommerceError):store.login("test@example.invalid","wrong")
    def test_lifecycle(self):
        store.add(self.uid,self.d["id"]);p=store.preview(self.uid);o=store.place(self.uid,p["confirmation_id"])
        step=25
        with patch.dict("os.environ",{"ORDER_STEP_SECONDS":str(step)}):
            for i,status in enumerate(store.STATES):
                with patch("app.store.time.time",return_value=o["created_at"]+step*i+0.5):
                    self.assertEqual(store.track(self.uid,o["order_id"])["status"],status)
    def test_eta(self):
        p=store.Profile(city="Bengaluru");r=store.RESTAURANTS[self.d["restaurant_id"]]
        self.assertGreater(store.eta(self.d,r,p),self.d["prep_minutes"])
if __name__=="__main__":unittest.main(verbosity=2)

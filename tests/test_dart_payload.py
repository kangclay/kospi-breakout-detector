import unittest
from unittest.mock import Mock
import requests
from dart_fundamentals import OpenDARTClient, OpenDARTError, report_period_for

def response(payload=None, bad=False, status=200):
    r=Mock(status_code=status)
    if bad:r.json.side_effect=ValueError("secret diagnostic body")
    else:r.json.return_value=payload
    return r

class PayloadTest(unittest.TestCase):
    def client(self, replies, attempts=4):
        s=Mock();s.get.side_effect=replies
        return OpenDARTClient("fixture-only",session=s,request_retries=attempts,retry_backoff=0),s
    def run_indices(self,c):return c.financial_indices(["00126380"],report_period_for("2026-12-23"))
    def test_invalid_then_valid(self):
        row={"corp_code":"00126380","idx_nm":"ROE","idx_val":"10"}
        c,s=self.client([response(bad=True),response({"status":"000","list":[row]}),response({"status":"013"}),response({"status":"013"})])
        self.assertEqual(self.run_indices(c),[row]);self.assertEqual(s.get.call_count,4)
    def test_repeated_invalid_is_failure(self):
        c,s=self.client([response(bad=True)]*4)
        with self.assertRaisesRegex(OpenDARTError,"non-JSON") as e:self.run_indices(c)
        self.assertNotIn("secret diagnostic body",str(e.exception));self.assertEqual(s.get.call_count,4)
    def test_valid_no_data(self):
        c,s=self.client([response({"status":"013"})]*3)
        self.assertEqual(self.run_indices(c),[]);self.assertEqual(s.get.call_count,3)
    def test_malformed_success(self):
        for bad in ({"status":"000"},{"status":"000","list":[]},{"status":"000","list":[{}]},[],{"status":"000","list":"bad"}):
            with self.subTest(bad=bad):
                c,s=self.client([response(bad)]*4)
                with self.assertRaises(OpenDARTError):self.run_indices(c)
                self.assertEqual(s.get.call_count,4)
    def test_terminal_status_is_not_retried(self):
        for status in ("010","020","021","100","800","900"):
            with self.subTest(status=status):
                c,s=self.client([response({"status":status,"message":"secret"})])
                with self.assertRaisesRegex(OpenDARTError,status) as e:self.run_indices(c)
                self.assertNotIn("secret",str(e.exception));self.assertEqual(s.get.call_count,1)
    def test_mixed_errors_share_budget(self):
        c,s=self.client([requests.ConnectTimeout(),response(status=503),response(bad=True),response(bad=True)])
        with self.assertRaises(OpenDARTError):self.run_indices(c)
        self.assertEqual(s.get.call_count,4)
    def test_partial_batch_cannot_succeed(self):
        row={"corp_code":"00126380","idx_nm":"ROE","idx_val":"10"}
        c,s=self.client([response({"status":"000","list":[row]})]+[response(bad=True)]*4)
        with self.assertRaises(OpenDARTError):self.run_indices(c)
        self.assertEqual(s.get.call_count,5)

    def test_last_failure_reports_network_not_prior_payload(self):
        c,s=self.client([response(bad=True),requests.ConnectTimeout()],attempts=2)
        with self.assertRaisesRegex(OpenDARTError,"ConnectTimeout"):self.run_indices(c)
        self.assertEqual(s.get.call_count,2)

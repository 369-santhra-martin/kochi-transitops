import unittest,json
from unittest.mock import patch,MagicMock
from gemini import generate
class GeminiTests(unittest.TestCase):
    @patch.dict('os.environ',{},clear=True)
    def test_disabled(self): self.assertEqual(generate('test',[])['status'],'not_configured')
    @patch.dict('os.environ',{'GEMINI_API_KEY':'fake','GEMINI_MODEL':'test-model'},clear=True)
    @patch('gemini.urlopen')
    def test_mock_request(self,call):
        response=MagicMock(); response.read.return_value=json.dumps({'candidates':[{'content':{'parts':[{'text':'mock response'}]}}]}).encode(); call.return_value.__enter__.return_value=response
        self.assertEqual(generate('test',[{'id':'x'}])['text'],'mock response')
        self.assertIn('test-model',call.call_args.args[0].full_url)

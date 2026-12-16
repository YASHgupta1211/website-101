"""Meta WhatsApp Cloud API: send texts, tap-to-pick lists, buttons and full-quality files; fetch photos.

Credentials stay in backend env. Errors carry only the HTTP status, never tokens,
media URLs, message text or Meta response bodies.
"""
import os

import httpx

MAX_PHOTO_BYTES = 10 * 1024 * 1024


class WhatsAppError(RuntimeError):
    pass


class PhotoTooLarge(WhatsAppError):
    pass


def _clip(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + '…'


class WhatsAppClient:
    def __init__(self):
        self.token = os.getenv('WHATSAPP_ACCESS_TOKEN', '').strip()
        self.phone_number_id = os.getenv('WHATSAPP_PHONE_NUMBER_ID', '').strip()
        if not self.token or not self.phone_number_id:
            raise WhatsAppError('WhatsApp is not configured.')
        version = os.getenv('WHATSAPP_GRAPH_VERSION', 'v23.0').strip()
        self.base = f'https://graph.facebook.com/{version}'

    def _request(self, method, url, **kwargs):
        headers = {'Authorization': f'Bearer {self.token}', **kwargs.pop('headers', {})}
        try:
            with httpx.Client(timeout=30, follow_redirects=False) as client:
                response = client.request(method, url, headers=headers, **kwargs)
        except httpx.RequestError:
            raise WhatsAppError('WhatsApp is temporarily unreachable.') from None
        if not response.is_success:
            raise WhatsAppError(f'WhatsApp request failed (HTTP {response.status_code}).')
        return response

    def _send(self, to, payload):
        self._request('POST', f'{self.base}/{self.phone_number_id}/messages', json={
            'messaging_product': 'whatsapp', 'recipient_type': 'individual', 'to': to, **payload})

    def send_text(self, to, body):
        self._send(to, {'type': 'text', 'text': {'body': _clip(body, 4096), 'preview_url': False}})

    def send_buttons(self, to, body, buttons):
        """Up to 3 reply buttons: [(id, title)], titles up to 20 characters."""
        self._send(to, {'type': 'interactive', 'interactive': {
            'type': 'button', 'body': {'text': _clip(body, 1024)},
            'action': {'buttons': [{'type': 'reply', 'reply': {'id': key, 'title': _clip(title, 20)}}
                                   for key, title in buttons[:3]]}}})

    def send_list(self, to, body, button, rows):
        """Up to 10 rows: [(id, title, description)]; titles up to 24 characters."""
        self._send(to, {'type': 'interactive', 'interactive': {
            'type': 'list', 'body': {'text': _clip(body, 4096)},
            'action': {'button': _clip(button, 20), 'sections': [{'title': _clip(button, 24), 'rows': [
                {'id': key, 'title': _clip(title, 24), **({'description': _clip(detail, 72)} if detail else {})}
                for key, title, detail in rows[:10]]}]}}})

    def send_document(self, to, data, filename, caption, mime='image/png'):
        """Sent as a file so WhatsApp delivers the exact bytes, without compressing the picture."""
        upload = self._request('POST', f'{self.base}/{self.phone_number_id}/media',
                               data={'messaging_product': 'whatsapp', 'type': mime},
                               files={'file': (filename, data, mime)})
        media_id = upload.json().get('id')
        if not media_id:
            raise WhatsAppError('WhatsApp did not accept the image.')
        self._send(to, {'type': 'document', 'document': {
            'id': media_id, 'filename': filename, 'caption': _clip(caption, 1024)}})

    def download_media(self, media_id, max_bytes=MAX_PHOTO_BYTES):
        info = self._request('GET', f'{self.base}/{media_id}').json()
        url = info.get('url')
        if not url or not url.startswith('https://'):
            raise WhatsAppError('The photo could not be fetched.')
        if int(info.get('file_size') or 0) > max_bytes:
            raise PhotoTooLarge('The photo is too large.')
        try:
            with httpx.Client(timeout=60, follow_redirects=False) as client:
                with client.stream('GET', url, headers={'Authorization': f'Bearer {self.token}'}) as response:
                    if not response.is_success:
                        raise WhatsAppError(f'The photo could not be fetched (HTTP {response.status_code}).')
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > max_bytes:
                            raise PhotoTooLarge('The photo is too large.')
        except httpx.RequestError:
            raise WhatsAppError('WhatsApp is temporarily unreachable.') from None
        return bytes(data)

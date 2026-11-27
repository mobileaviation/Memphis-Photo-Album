import smtplib
import socket
import ssl
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import mail
from app.config import _mail_domain, settings
from app.database import Base
from app.models import Album, User
from app.routers.auth import activate, activation_info, login
from app.routers.users import (
    create_user,
    delete_user,
    resend_invitation,
    test_mail,
    update_user,
)
from app.schemas import (
    ActivationIn,
    ActivationTokenIn,
    LoginIn,
    TestMailIn,
    UserCreate,
    UserUpdate,
)
from app.security import hash_activation_token, hash_password, verify_password


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.admin = User(username='admin', display_name='Admin', role='admin',
                          is_active=True, password_hash=hash_password('Admin123!'))
        self.album = Album(name='Family', slug='family')
        self.db.add_all([self.admin, self.album])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def invite(self, **overrides):
        payload = dict(username='alex', display_name='Alex', email='alex@example.com',
                       role='viewer', album_id=self.album.id)
        payload.update(overrides)
        with patch('app.routers.users.send_activation_email') as send:
            result = create_user(UserCreate(**payload), self.admin, self.db)
        return result, send.call_args.args[1]

    def test_creation_sends_email_and_stores_only_hash_for_five_days(self):
        before = datetime.utcnow()
        result, token = self.invite()
        user = self.db.get(User, result.user.id)
        self.assertTrue(result.mail_sent)
        self.assertFalse(user.is_active)
        self.assertTrue(result.user.invitation_pending)
        self.assertEqual(user.activation_token_hash, hash_activation_token(token))
        self.assertNotEqual(user.activation_token_hash, token)
        self.assertGreaterEqual(user.activation_expires_at, before + timedelta(days=5))
        self.assertLessEqual(user.activation_expires_at, datetime.utcnow() + timedelta(days=5))
        self.assertNotIn(token, result.model_dump_json())

    def test_activation_sets_password_allows_login_and_consumes_link(self):
        result, token = self.invite()
        info = activation_info(ActivationTokenIn(token=token), self.db)
        self.assertEqual(info.username, 'alex')
        activate(ActivationIn(token=token, password='MyPassword123!'), self.db)
        user = self.db.get(User, result.user.id)
        self.assertTrue(user.is_active)
        self.assertIsNone(user.activation_token_hash)
        self.assertIsNone(user.activation_expires_at)
        self.assertTrue(verify_password('MyPassword123!', user.password_hash))
        session = login(LoginIn(username='alex', password='MyPassword123!'), self.db)
        self.assertEqual(session.user.id, user.id)
        with self.assertRaises(HTTPException):
            activate(ActivationIn(token=token, password='OtherPassword!'), self.db)

    def test_expired_token_cannot_activate_or_return_account_info(self):
        result, token = self.invite()
        user = self.db.get(User, result.user.id)
        user.activation_expires_at = datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        for action, payload in [(activation_info, ActivationTokenIn(token=token)),
                                (activate, ActivationIn(token=token, password='Password123!'))]:
            with self.assertRaises(HTTPException) as error:
                action(payload, self.db)
            self.assertIn('expired', error.exception.detail)
        self.assertFalse(user.is_active)

    def test_bad_tokens_and_short_passwords_are_rejected(self):
        with self.assertRaises(HTTPException):
            activate(ActivationIn(token='bad-token' * 5, password='Password123!'), self.db)
        with self.assertRaises(ValidationError):
            ActivationIn(token='a' * 43, password='short')
        with self.assertRaises(ValidationError):
            UserCreate(username='alex', display_name='Alex')

    def test_resend_rotates_token_and_extends_expiry(self):
        result, old_token = self.invite()
        user = self.db.get(User, result.user.id)
        user.activation_expires_at = datetime.utcnow() - timedelta(days=1)
        self.db.commit()
        with patch('app.routers.users.send_activation_email') as send:
            resent = resend_invitation(user.id, self.admin, self.db)
        new_token = send.call_args.args[1]
        self.assertTrue(resent.mail_sent)
        self.assertNotEqual(old_token, new_token)
        with self.assertRaises(HTTPException):
            activation_info(ActivationTokenIn(token=old_token), self.db)
        activation_info(ActivationTokenIn(token=new_token), self.db)

    def test_mail_failure_is_explicit_and_account_remains_inactive(self):
        with patch('app.routers.users.send_activation_email', side_effect=mail.MailDeliveryError('Delivery failed')):
            result = create_user(UserCreate(username='alex', display_name='Alex',
                                 email='alex@example.com', role='admin'), self.admin, self.db)
        self.assertFalse(result.mail_sent)
        self.assertEqual(result.detail, 'Delivery failed')
        self.assertFalse(result.user.is_active)
        self.assertTrue(result.user.invitation_pending)

    def test_active_and_disabled_existing_accounts_cannot_receive_activation_invite(self):
        with self.assertRaises(HTTPException):
            resend_invitation(self.admin.id, self.admin, self.db)
        disabled = User(username='disabled', display_name='Disabled', role='viewer',
                        is_active=False, password_hash='unused')
        self.db.add(disabled)
        self.db.commit()
        with self.assertRaises(HTTPException):
            resend_invitation(disabled.id, self.admin, self.db)

    def test_pending_accounts_cannot_be_enabled_or_given_a_password_by_admin(self):
        result, token = self.invite()
        for payload in [UserUpdate(is_active=True), UserUpdate(password='Password123!')]:
            with self.assertRaises(HTTPException):
                update_user(result.user.id, payload, self.admin, self.db)
            self.db.rollback()
        # Saving an unchanged inactive status does not invalidate the invitation.
        update_user(result.user.id, UserUpdate(is_active=False), self.admin, self.db)
        activation_info(ActivationTokenIn(token=token), self.db)

    def test_email_change_invalidates_old_link_and_resend_uses_new_email(self):
        result, token = self.invite()
        update_user(result.user.id, UserUpdate(email='new@example.com'), self.admin, self.db)
        with self.assertRaises(HTTPException):
            activation_info(ActivationTokenIn(token=token), self.db)
        with patch('app.routers.users.send_activation_email') as send:
            resend_invitation(result.user.id, self.admin, self.db)
        self.assertEqual(send.call_args.args[0].email, 'new@example.com')

    def test_pending_admin_can_be_edited_and_deleted_without_affecting_only_active_admin(self):
        result, _ = self.invite(role='admin')
        update_user(result.user.id, UserUpdate(display_name='Updated'), self.admin, self.db)
        delete_user(result.user.id, self.admin, self.db)
        self.assertIsNone(self.db.get(User, result.user.id))
        self.assertTrue(self.admin.is_active)

    def test_email_is_required_and_duplicates_are_rejected(self):
        with self.assertRaises(HTTPException):
            self.invite(email='   ')
        self.invite()
        with self.assertRaises(HTTPException) as error:
            self.invite(username='other')
        self.assertEqual(error.exception.status_code, 409)

    def test_test_mail_endpoint_validates_address_and_returns_diagnostics(self):
        with patch('app.routers.users.send_test_email') as send:
            result = test_mail(TestMailIn(email=' admin@example.com '), self.admin)
        send.assert_called_once_with('admin@example.com', include_links=True, plain_text=False, custom_text=None)
        self.assertTrue(result.mail_sent)
        self.assertEqual(result.detail, 'Test e-mail sent.')

        with patch('app.routers.users.send_test_email',
                   side_effect=mail.MailDeliveryError('Test e-mail failed during authentication. Check credentials.')):
            result = test_mail(TestMailIn(email='admin@example.com'), self.admin)
        self.assertFalse(result.mail_sent)
        self.assertIn('during authentication', result.detail)

        with patch('app.routers.users.send_test_email',
                   side_effect=mail.MailNotConfigured('Set SMTP_HOST.')):
            result = test_mail(TestMailIn(email='admin@example.com'), self.admin)
        self.assertFalse(result.mail_sent)
        self.assertEqual(result.detail, 'Set SMTP_HOST.')

        with self.assertRaises(ValidationError):
            TestMailIn(email='')
        for address in ('   ', 'not-an-address', 'missing@domain'):
            with self.subTest(address=address), patch('app.routers.users.send_test_email') as send:
                with self.assertRaises(HTTPException) as error:
                    test_mail(TestMailIn(email=address), self.admin)
                self.assertEqual(error.exception.status_code, 400)
                send.assert_not_called()


class MailTests(unittest.TestCase):
    def setUp(self):
        self.settings = replace(settings, public_base_url='https://example.com/photos',
                                mail_from='MeMenTos <mementos@example.com>',
                                mail_reply_to='mementos@example.com', smtp_host='smtp.example.com',
                                smtp_username='mailer', smtp_password='secret', smtp_security='starttls')
        self.user = SimpleNamespace(id=123, username='alex', display_name='<Alex>', email='alex@example.com')

    def test_url_preserves_subfolder_and_secret_is_in_fragment(self):
        for base, expected in [('https://example.com/photos', 'https://example.com/photos/activate#token=test'),
                               ('https://example.com/', 'https://example.com/activate#token=test')]:
            with patch.object(mail, 'settings', replace(self.settings, public_base_url=base)):
                self.assertEqual(mail.activation_url('test'), expected)
        self.assertEqual(_mail_domain('https://example.com:8443/photos'), 'example.com')

    def test_multipart_message_reply_address_expiry_and_escaping(self):
        with patch.object(mail, 'settings', self.settings):
            message = mail._message(self.user, 'a' * 43)
        self.assertEqual(message['Reply-To'], 'mementos@example.com')
        self.assertEqual(message['To'], 'alex@example.com')
        self.assertIn('5 days', message.get_body(preferencelist=('plain',)).get_content())
        self.assertIn('&lt;Alex&gt;', message.get_body(preferencelist=('html',)).get_content())

    def test_test_mail_endpoint_passes_format_options(self):
        with patch('app.routers.users.send_test_email') as send:
            result = test_mail(TestMailIn(
                email='admin@example.com', include_links=False, plain_text=True,
            ), self.user)
        self.assertTrue(result.mail_sent)
        send.assert_called_once_with('admin@example.com', include_links=False, plain_text=True, custom_text=None)

    def test_custom_message_validation_and_endpoint(self):
        for text in ('', ' \n ', 'x' * 10001):
            with self.subTest(text_length=len(text)), self.assertRaises(ValidationError):
                TestMailIn(email='admin@example.com', custom_text=text)
        with patch('app.routers.users.send_test_email') as send:
            test_mail(TestMailIn(email='admin@example.com', custom_text='My test'), self.user)
        send.assert_called_once_with(
            'admin@example.com', include_links=True, plain_text=False, custom_text='My test',
        )

    def test_custom_message_contains_only_supplied_text(self):
        text = 'My custom test\nSecond line: <not HTML> café'
        with patch.object(mail, 'settings', self.settings):
            message = mail._test_message('admin@example.com', custom_text=text)
        self.assertFalse(message.is_multipart())
        self.assertEqual(message.get_content_type(), 'text/plain')
        self.assertEqual(message.get_content(), text + '\n')
        self.assertEqual(message['Reply-To'], self.settings.mail_reply_to)
        smtp = MagicMock()
        smtp.send_message.return_value = {}
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', return_value=smtp):
            mail.send_test_email('admin@example.com', custom_text=text)
        self.assertEqual(smtp.send_message.call_args.args[0].get_content(), text + '\n')

    def test_test_message_format_and_link_options(self):
        for include_links in (True, False):
            for plain_text in (True, False):
                with self.subTest(include_links=include_links, plain_text=plain_text), \
                        patch.object(mail, 'settings', self.settings):
                    message = mail._test_message(
                        'admin@example.com', include_links=include_links, plain_text=plain_text,
                    )
                    self.assertEqual(message.is_multipart(), not plain_text)
                    if plain_text:
                        self.assertEqual(message.get_content_type(), 'text/plain')
                    for part in message.walk():
                        if part.get_content_type() in ('text/plain', 'text/html'):
                            body = part.get_content()
                            self.assertEqual('https://example.com/photos' in body, include_links)
                            self.assertEqual('Application URL' in body, include_links)
                            self.assertNotIn('secret', body)

    def test_test_message_shows_delivery_settings_without_secrets(self):
        with patch.object(mail, 'settings', self.settings):
            message = mail._test_message('admin@example.com')
        self.assertEqual(message['To'], 'admin@example.com')
        self.assertEqual(message['Reply-To'], 'mementos@example.com')
        body = message.get_body(preferencelist=('plain',)).get_content()
        self.assertIn('https://example.com/photos', body)
        self.assertIn('smtp.example.com:587 (starttls)', body)
        self.assertIn('MeMenTos <mementos@example.com>', body)
        self.assertIn('If you received it', body)
        self.assertNotIn('secret', body)
        self.assertIn('Test e-mail', message.get_body(preferencelist=('html',)).get_content())

    def test_test_email_uses_same_authenticated_transport(self):
        smtp = MagicMock()
        smtp.send_message.return_value = {}
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', return_value=smtp):
            mail.send_test_email('admin@example.com')
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with('mailer', 'secret')
        message = smtp.send_message.call_args.args[0]
        self.assertEqual(message['To'], 'admin@example.com')
        self.assertIn('test e-mail', message['Subject'])

    def test_test_email_failure_is_reported_as_a_test_message(self):
        smtp = MagicMock()
        smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b'private server detail')
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', return_value=smtp):
            with self.assertRaises(mail.MailDeliveryError) as error:
                mail.send_test_email('admin@example.com')
        self.assertIn('Test e-mail failed during authentication', str(error.exception))
        self.assertNotIn('private server detail', str(error.exception))

    def test_test_email_requires_complete_configuration(self):
        for config in [replace(self.settings, smtp_host=''),
                       replace(self.settings, public_base_url=''),
                       replace(self.settings, public_base_url='https://user:secret@example.com')]:
            with self.subTest(public_base_url=config.public_base_url, smtp_host=config.smtp_host), \
                    patch.object(mail, 'settings', config), patch.object(mail.smtplib, 'SMTP') as smtp:
                with self.assertRaises(mail.MailNotConfigured):
                    mail.send_test_email('admin@example.com')
                smtp.assert_not_called()

    def test_starttls_and_authenticated_delivery(self):
        smtp = MagicMock()
        smtp.send_message.return_value = {}
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', return_value=smtp):
            mail.send_activation_email(self.user, 'a' * 43)
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once_with('mailer', 'secret')
        smtp.send_message.assert_called_once()

    def test_ssl_delivery_does_not_starttls(self):
        smtp = MagicMock()
        smtp.send_message.return_value = {}
        with patch.object(mail, 'settings', replace(self.settings, smtp_security='ssl')), patch.object(mail.smtplib, 'SMTP_SSL', return_value=smtp):
            mail.send_activation_email(self.user, 'a' * 43)
        smtp.starttls.assert_not_called()

    def test_missing_config_and_invalid_urls_do_not_send(self):
        for config in [replace(self.settings, smtp_host=''),
                       replace(self.settings, public_base_url=''),
                       replace(self.settings, public_base_url='https://user:secret@example.com'),
                       replace(self.settings, smtp_security='invalid')]:
            with patch.object(mail, 'settings', config), patch.object(mail.smtplib, 'SMTP') as smtp:
                with self.assertRaises(mail.MailNotConfigured):
                    mail.send_activation_email(self.user, 'a' * 43)
                smtp.assert_not_called()

    def test_delivery_failure_is_reported_without_returning_server_details(self):
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', side_effect=smtplib.SMTPException('Private server detail')):
            with self.assertRaises(mail.MailDeliveryError) as error:
                mail.send_activation_email(self.user, 'a' * 43)
        self.assertNotIn('Private server detail', str(error.exception))

    def test_safe_diagnostics_identify_common_failure_reasons(self):
        cases = [
            (smtplib.SMTPAuthenticationError(535, b'secret password'), 'authentication', 'SMTP_USERNAME', '535'),
            (smtplib.SMTPSenderRefused(550, b'private sender details', 'private@example.com'), 'message delivery', 'MAIL_FROM', '550'),
            (smtplib.SMTPRecipientsRefused({'private@example.com': (550, b'secret activation token')}), 'message delivery', 'recipient', '550'),
            (ssl.SSLCertVerificationError('private certificate detail'), 'connection', 'certificate verification', None),
            (ssl.SSLError('private TLS detail'), 'TLS negotiation', 'SMTP_SECURITY', None),
            (socket.gaierror('private DNS detail'), 'connection', 'DNS', None),
            (ConnectionRefusedError('private connection detail'), 'connection', 'refused', None),
            (TimeoutError('private timeout detail'), 'connection', 'timed out', None),
            (smtplib.SMTPNotSupportedError('private auth detail'), 'authentication', 'authentication', None),
            (smtplib.SMTPNotSupportedError('private TLS detail'), 'TLS negotiation', 'STARTTLS', None),
            (smtplib.SMTPDataError(554, b'secret message content'), 'message delivery', 'rejected the message', '554'),
            (smtplib.SMTPServerDisconnected('private disconnect detail'), 'server greeting', 'disconnected', None),
        ]
        for exception, stage, hint, code in cases:
            with self.subTest(exception=type(exception).__name__, stage=stage):
                detail = mail._delivery_failure(exception, stage)
                self.assertIn(hint, detail)
                self.assertIn(stage, detail)
                if code:
                    self.assertIn(f'SMTP status: {code}', detail)
                for secret in ('private@example.com', 'secret password', 'secret activation token', 'secret message content', 'private certificate detail'):
                    self.assertNotIn(secret, detail)

    def test_real_send_path_reports_authentication_stage_and_status(self):
        smtp = MagicMock()
        smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b'do not expose this server response')
        with patch.object(mail, 'settings', self.settings), patch.object(mail.smtplib, 'SMTP', return_value=smtp):
            with self.assertLogs('photoalbum.mail', level='WARNING') as logs:
                with self.assertRaises(mail.MailDeliveryError) as error:
                    mail.send_activation_email(self.user, 'secret-activation-token')
        self.assertIn('during authentication', str(error.exception))
        self.assertIn('SMTP status: 535', str(error.exception))
        self.assertNotIn('do not expose', str(error.exception))
        self.assertNotIn('secret-activation-token', ''.join(logs.output))
        self.assertNotIn('do not expose', ''.join(logs.output))


class DeploymentMailSettingsTests(unittest.TestCase):
    def test_env_updates_public_url_and_reply_address_but_preserves_smtp_secrets(self):
        script = (Path(__file__).resolve().parents[2] / 'deploy/deploy-linux.sh').read_text()
        writer = script.split('write_env_file() {', 1)[1].split("<<'PY'\n", 1)[1].split('\nPY', 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / '.env'
            env_file.write_text('SMTP_HOST=private-relay\nSMTP_PASSWORD="keep=this-secret"\nMAIL_FROM=existing@example.net\n')
            env = {
                'MEMENTOS_ENV_FILE': str(env_file), 'MEMENTOS_DB_HOST': 'localhost',
                'MEMENTOS_DB_PORT': '3306', 'MEMENTOS_DB_NAME': 'test', 'MEMENTOS_DB_USER': 'test',
                'MEMENTOS_DB_PASSWORD': 'db-secret', 'MEMENTOS_SECRET_KEY': 'signing-secret',
                'MEMENTOS_CORS_ORIGINS': 'https://example.com', 'MEMENTOS_MEDIA_ROOT': 'media',
                'MEMENTOS_VAPID_SUBJECT': 'mailto:admin@example.com',
                'MEMENTOS_PUBLIC_BASE_URL': 'https://example.com/photos',
                'MEMENTOS_MAIL_REPLY_TO': 'mementos@example.com',
            }
            with patch.dict(os.environ, env):
                exec(compile(writer, 'deploy-env-writer', 'exec'), {})
                first = env_file.read_text()
                exec(compile(writer, 'deploy-env-writer', 'exec'), {})
                self.assertEqual(first, env_file.read_text())
                self.assertIn('PUBLIC_BASE_URL=https://example.com/photos\n', first)
                self.assertIn('MAIL_REPLY_TO=mementos@example.com\n', first)
                self.assertIn('SMTP_PASSWORD="keep=this-secret"\n', first)
                self.assertIn('SMTP_HOST=private-relay\n', first)
                self.assertIn('MAIL_FROM=existing@example.net\n', first)
                # Reflect a deployment path/scheme change on the next update.
                os.environ['MEMENTOS_PUBLIC_BASE_URL'] = 'http://example.com'
                exec(compile(writer, 'deploy-env-writer', 'exec'), {})
                self.assertIn('PUBLIC_BASE_URL=http://example.com\n', env_file.read_text())


if __name__ == '__main__':
    unittest.main()

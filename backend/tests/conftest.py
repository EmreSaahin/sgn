"""Testler gerçek hesap veritabanına dokunmasın: app içe aktarılmadan önce geçici dosya seç."""

import os
import tempfile

os.environ["AUTH_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="clubcheck-test-"), "test.db")

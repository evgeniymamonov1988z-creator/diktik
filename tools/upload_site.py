"""Upload built Diktik installers to the site root over FTP."""
import ftplib
import os
import sys

FILES = ['dist/Ustanovka Diktik VoiceNote.exe', 'dist/Diktik-Full-Setup.exe']
REMOTE_DIR = '/domains/evgeniymamonov.com/public_html'


def main():
    host = os.environ.get('FTP_HOST', '').replace('ftp://', '').strip('/')
    user = os.environ.get('FTP_USER', 'a1306338')
    password = os.environ.get('FTP_PASSWORD', '')
    if not host or not password:
        print('FTP_HOST/FTP_PASSWORD not set')
        sys.exit(1)
    ftp = ftplib.FTP(host, timeout=180)
    ftp.login(user, password)
    ftp.cwd(REMOTE_DIR)
    uploaded = 0
    for path in FILES:
        if not os.path.exists(path):
            print('skip (not built in this job):', path)
            continue
        name = os.path.basename(path)
        size = os.path.getsize(path)
        with open(path, 'rb') as f:
            ftp.storbinary('STOR ' + name, f)
        remote = ftp.size(name)
        print(name, '->', remote, 'of', size)
        if remote != size:
            raise SystemExit('size mismatch: ' + name)
        uploaded += 1
    ftp.quit()
    if uploaded == 0:
        raise SystemExit('no installers found to upload')


if __name__ == '__main__':
    main()

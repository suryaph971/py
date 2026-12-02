#!/usr/bin/env python3
"""Optimizer: upload APPROVED queue items to YouTube (Data API v3, OAuth).

  upload.py              # dry run: shows what would be uploaded
  upload.py --go         # really upload every item with status 'approved'
Setup: put OAuth desktop-client JSON at youtube_team/client_secret.json, then
  pip install google-api-python-client google-auth-oauthlib
First --go opens a browser consent flow and stores youtube_team/token.json.
Quota: each upload costs 1600 of the default 10,000 daily units (~6 uploads/day).
Unverified API projects can only upload as private until Google audits the project.
"""
import argparse
import sys

from common import PUBLISH, ROOT, read_json, write_json

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]


def service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    tok, secret = ROOT / "token.json", ROOT / "client_secret.json"
    creds = Credentials.from_authorized_user_file(str(tok), SCOPES) if tok.exists() else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secret.exists():
                sys.exit("Missing client_secret.json - see README 'YouTube credentials'.")
            creds = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES).run_local_server(port=0)
        tok.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def upload_one(yt, it, category):
    from googleapiclient.http import MediaFileUpload
    status = {"privacyStatus": it.get("privacy", "private"), "selfDeclaredMadeForKids": False}
    if it.get("publish_at"):
        status.update(privacyStatus="private", publishAt=it["publish_at"])
    body = {"snippet": {"title": it["title"], "description": it["description"], "tags": it["tags"], "categoryId": category},
            "status": status}
    req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(it["file"], chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--go", action="store_true")
    a = ap.parse_args()
    qpath = PUBLISH / "queue.json"
    q = read_json(qpath, {"items": []})
    todo = [i for i in q["items"] if i["status"] == "approved"]
    if not todo:
        print("Nothing approved. Manager must run: publish_queue.py approve ID")
        return
    cat = read_json(ROOT / "config.json", {}).get("upload", {}).get("category_id", "27")
    if not a.go:
        for i in todo:
            print(f"[dry run] would upload {i['id']} as {i['privacy']}"
                  f"{' scheduled ' + i['publish_at'] if i.get('publish_at') else ''}: {i['title']}")
        print("Re-run with --go to publish.")
        return
    yt = service()
    for i in todo:
        try:
            vid = upload_one(yt, i, cat)
            i.update(status="uploaded", video_id=vid, url=f"https://youtube.com/shorts/{vid}")
            print(f"uploaded {i['id']} -> {i['url']}")
        except Exception as e:  # keep going; record failure
            i.update(status="failed", error=str(e)[:300])
            print(f"FAILED {i['id']}: {e}")
        write_json(qpath, q)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Fetch the data sheet LCSC shows for a part into datasheets/ (which git ignores: the sheets are the makers').

    python3 tools/fetch_datasheet.py C535146=esd103 C730243=74hc595bq

LCSC serves an HTML page with the PDF's address inside it.
"""
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()


for a in sys.argv[1:]:
    code, name = a.split("=")
    out = os.path.join(ROOT, "datasheets", "%s_%s.pdf" % (name, code))
    try:
        page = get("https://www.lcsc.com/datasheet/%s.pdf" % code)
        if page[:4] != b"%PDF":
            urls = re.findall(rb'https://datasheet\.lcsc\.com/[^"\' ]+\.pdf[^"\' ]*', page)
            page = get(urls[0].decode()) if urls else page
        if page[:4] == b"%PDF":
            open(out, "wb").write(page)
            print("ok", os.path.relpath(out, ROOT), len(page))
        else:
            print("no PDF for", code)
    except Exception as e:                              # a missing sheet is reported, not fatal
        print("failed", code, e)

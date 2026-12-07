from test_common import Test
from test_manifests_data import ver_dict
import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import iiif_downloader  # import ../iiif_downloader.py
import json
import logging
import argparse


class TestRetryOptionsInit(Test):
    def run(self, max_retries, retry_on_429, retry_on_read_timeout):
        retry_options = iiif_downloader.Retry_Options(max_retries, retry_on_429, retry_on_read_timeout)


class TestGetPages(Test):
    def run(self, pages_string):
        self.result = iiif_downloader.get_pages(pages_string)


class TestSanitizeLabel(Test):
    def run(self, label):
        self.result = iiif_downloader.sanitize_label(label, "")


class TestGetExtension(Test):
    def run(self, mime_type, file_id):
        self.result = iiif_downloader.get_extension(mime_type, file_id, 0)


class TestMatchURIPattern(Test):
    def run(self, uri):
        status = iiif_downloader.match_uri_pattern(uri)
        self.result = {
            'base':     status.group('base'),
            'region':   status.group('region'),
            'size':     status.group('size'),
            'rotation': status.group('rotation'),
            'quality':  status.group('quality'),
            'format':   status.group('format')
        }


class TestSanitizeName(Test):
    def run(self, title):
        self.result = iiif_downloader.sanitize_name(title)


class TestIsUrl(Test):
    def run(self, url):
        self.result = iiif_downloader.is_url(url)


class TestColoredText(Test):
    def run(self, text, no_color, code):
        downloader = iiif_downloader.IIIF_Downloader(
            "", ".", 1, -1, False, False, False, 0, "", 1, "", no_color)
        self.result = downloader.colored_text(text, code)


class TestReadManifest_GetVersion(Test):
    def run(self, file_name):
        downloader = iiif_downloader.IIIF_Downloader()

        d = iiif_downloader.open_json_file(file_name, "")
        downloader.get_iiif_version(d)
        self.result = downloader.version


class TestReadManifest_TotPages(Test):
    def run(self, file_name, version):
        downloader = iiif_downloader.IIIF_Downloader()
        downloader.json_file = file_name

        if (version == '2'):
            reader = downloader.read_iiif_manifest2
        else:
            reader = downloader.read_iiif_manifest3

        with open(downloader.json_file) as f:
            reader(json.load(f))
            self.result = len(downloader.pages)


class TestReadManifest_Metadata(Test):
    def run(self, file_name, version):
        downloader = iiif_downloader.IIIF_Downloader()
        downloader.json_file = file_name

        if (version == '2'):
            reader = downloader.read_iiif_manifest2
        else:
            reader = downloader.read_iiif_manifest3

        with open(downloader.json_file) as f:
            reader(json.load(f))
        downloader.export_metadata("tmp.json")
        with open("tmp.json") as f:
            d = json.load(f)
            self.result = len(d["pages"])
        os.remove("tmp.json")


class TestReadManifest_TotNA(Test):
    def run(self, file_name, version):
        downloader = iiif_downloader.IIIF_Downloader()
        downloader.json_file = file_name

        if (version == '2'):
            reader = downloader.read_iiif_manifest2
        else:
            reader = downloader.read_iiif_manifest3

        with open(downloader.json_file) as f:
            reader(json.load(f))
            na_cnt = 0
            for p in downloader.pages:
                if (len(p.id) == 0):
                    na_cnt += 1
            self.result = na_cnt


# MAIN

# Set parser and verbosity
parser = argparse.ArgumentParser(
    formatter_class=argparse.ArgumentDefaultsHelpFormatter)
parser.add_argument(
    "-m", "--metadata", action="store_true",
    help="Run metadata tests")
parser.add_argument(
    "-v", "--verbose", default=logging.INFO, action="store_const",
    dest="logging_level", const=logging.DEBUG,
    help="Print a verbose output")
parser.add_argument(
    "-q", "--quiet", default=logging.INFO, action="store_const",
    dest="logging_level", const=logging.ERROR,
    help="Activate quiet mode and print only error messages")
parser_args = vars(parser.parse_args())
logging.basicConfig(level=parser_args["logging_level"], format="%(message)s")

# Page property (mutable) initialization
logging.info("Page property initialization test")
default_downloader = iiif_downloader.IIIF_Downloader()
default_page = iiif_downloader.Page()
default_downloader.pages.append(default_page)
assert len(default_downloader.pages) == 1
default_downloader = iiif_downloader.IIIF_Downloader()
assert len(default_downloader.pages) == 0

# Retry options initialization (exceptions)
logging.info("Retry options initialization tests")
err_max_retries = [-1, 0, 0, 0, 5]
err_retry_on_429 =     [True, True,  False, True, False]
err_retry_on_timeout = [True, False, True,  True, False]
test = TestRetryOptionsInit("no-ref")
for mr, r429, rtimeout in zip(err_max_retries, err_retry_on_429, err_retry_on_timeout):
    test.run_and_check_exception(mr, r429, rtimeout)

# Page range
logging.info("Page range tests")
pages_strings = [
    "1-2",
    "10-20",
    "10-10",
    "all",
]
refs = [
    [1, 2],
    [10, 20],
    [10, 10],
    [1, -1]
]
for pages_string, ref in zip(pages_strings, refs):
    test = TestGetPages(ref)
    test.run_and_check_ref(pages_string)
test = TestGetPages("no-ref")
err_pages_strings = [
    "5-1",  # lastpage < firstpage
    "",
    "-10-20",
    "10--20",
    "-10--20",
    "a-b",
    "a-1",
    "1-b",
    "string",
    "10",
    10,
]
for err_pages_string in err_pages_strings:
    test.run_and_check_exception(err_pages_string)

# Sanitize label
logging.info("Sanitize label tests")
labels = [
    "string_to_test",
    ["string_to_test"],
    ["string_to_test", "string_to_test_2"],
    {"@value": "string_to_test"},
    {"key": "val"},
    100,
]
refs = [
    "string_to_test",
    "string_to_test",
    "string_to_test",
    "string_to_test",
    "None",
    "100",
]
for label, ref in zip(labels, refs):
    test = TestSanitizeLabel(ref)
    test.run_and_check_ref(label)

# Get extension
logging.info("Get extension tests")
mime_types = [
    "image/jpeg",
    "image/jpg",
    "image/tiff",
    "image/png",
    "image/gif",
    "image/jp2",
    "application/pdf",
    "image/webp",
    "something/else",
]
refs = [
    ".jpg",
    ".jpg",
    ".tif",
    ".png",
    ".gif",
    ".jp2",
    ".pdf",
    ".webp",
    "NA",
]
for mime_type, ref in zip(mime_types, refs):
    test = TestGetExtension(ref)
    test.run_and_check_ref(mime_type, "file_id")
# Checking priority to extension taken from default.ext file ID
for mime_type in mime_types:
    for ref in refs[:-1]:  # remove NA from refs
        test = TestGetExtension(ref)
        test.run_and_check_ref(mime_type, "path/to/file/default" + ref)

# Match URI pattern
logging.info("Match URI pattern tests")
uri_base = "https://content.staatsbibliothek-berlin.de/dc/785884734-0001"
region_list = ["full", "square", "125,15,120,140", "pct:41.6,7.5,40,70"]
size_list = ["full", "max", "^max", "150,", "^360,", ",150", ",^240", "pct:50",
             "pct:120", "225,100", "^360,360", "!225,100", "^!360,360"]
rotation_list = ["0", "22.5", "!0"]
quality_list = ["color", "gray", "bitonal", "default"]
format_list = ["jpg", "tif", "png", "gif", "jp2", "pdf", "webp"]
for r in region_list:
    for s in size_list:
        for rot in rotation_list:
            for q in quality_list:
                for f in format_list:
                    uri = uri_base + '/' + r + '/' + s + '/' + rot + '/' + q + '.' + f
                    ref = {
                        'base': uri_base,
                        'region': r,
                        'size': s,
                        'rotation': rot,
                        'quality': q,
                        'format': f
                    }
                    test = TestMatchURIPattern(ref)
                    test.run_and_check_ref(uri)

# Sanitize name
logging.info("Sanitize name tests")
names = [
    "name\\with\\backslashes",
    "name/with/slashes",
    "name:with:colon",
    "name*with*asterisk",
    "name?with?question?marks",
    "name\"with\"quotation\"marks",
    "name<with<less-than<sign",
    "name>with>greater-than>sign",
    "verylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongname",
    "verylongname/with/slashes:and:colonverylongname/with/slashes:and:colonverylongname/with/slashes:and:colonverylongname/with/slashes:and:colon",
]
refs = [
    "name with backslashes",
    "name with slashes",
    "namewithcolon",
    "name with asterisk",
    "namewithquestionmarks",
    "namewithquotationmarks",
    "namewithless-thansign",
    "namewithgreater-thansign",
    "verylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnameverylongnamevery",
    "verylongname with slashesandcolonverylongname with slashesandcolonverylongname with slashesandcolonv"
]
for name, ref in zip(names, refs):
    test = TestSanitizeName(ref)
    test.run_and_check_ref(name)

# Is url
logging.info("Is url tests")
urls = [
    "https://www.wikipedia.org",
    "HTTPS://www.wikipedia.org",
    "http://www.wikipedia.org",
    "not_an_url",
]
refs = [
    True,
    True,
    True,
    False
]

for url, ref in zip(urls, refs):
    test = TestIsUrl(ref)
    test.run_and_check_ref(url)

# Colored text
logging.info("Colored text tests")
environment_variables = ["", "0", "1"]  # no-color.org: "present and not an empty string (regardless of its value)"
no_color_flags = [True, False]
escape_codes = [91, 92]
for env in environment_variables:
    os.environ["NO_COLOR"] = env
    for no_color in no_color_flags:
        for code in escape_codes:
            text = "text_to_color"
            ref = "text_to_color" if no_color or env != "" else "\033[" + str(code) + "mtext_to_color\033[0m"
            test = TestColoredText(ref)
            test.run_and_check_ref(text, no_color, code)
del os.environ["NO_COLOR"]

# Manifests
logging.info("Manifests tests")
for version in ["2", "3"]:
    for i in range(len(ver_dict[version]['ids'])):
        file_name = 'manifests' + version + '/manifest' + str(i).zfill(2) + '.json'

        # Get version
        ref = int(version)
        test = TestReadManifest_GetVersion(ref)
        test.run_and_check_ref(file_name)

        # Tot pages
        ref = ver_dict[version]['ids'][i]['tot']
        test = TestReadManifest_TotPages(ref)
        test.run_and_check_ref(file_name, version)

        # Metadata (file is saved multiple times, it can be resource-consuming)
        if (parser_args['metadata']):
            ref = ver_dict[version]['ids'][i]['tot']
            test = TestReadManifest_Metadata(ref)
            test.run_and_check_ref(file_name, version)

        # Tot N/A
        ref = ver_dict[version]['ids'][i]['na']
        test = TestReadManifest_TotNA(ref)
        test.run_and_check_ref(file_name, version)

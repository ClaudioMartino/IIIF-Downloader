"""Download all images from an IIIF manifest."""

__version__ = "1.4.0"

import logging
from re import match, Match
import argparse
import json
import time
import os
from shutil import rmtree, make_archive
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from http.client import HTTPResponse
from typing import List, Dict, Any
from ssl import create_default_context, CERT_NONE
from concurrent.futures import ThreadPoolExecutor
from random import randint

issue_str = "\nPLEASE submit a bug report to \
https://github.com/ClaudioMartino/IIIF-Downloader/issues \
and include the manifest"


# Support classes

class Retry_Options:
    """A class containing the retry options set by the user."""
    def __init__(self, max_retries: int = 0, retry_on_429: bool = False,
                 retry_on_read_timeout: bool = False) -> None:
        if max_retries < 0:
            raise Exception(
                "Invalid number of max retries (" + str(max_retries) + ")")
        if max_retries == 0 and (retry_on_429 or retry_on_read_timeout):
            raise Exception(
                "You cannot retry the downloads with 0 max retries")
        if max_retries > 0 and not (retry_on_429 or retry_on_read_timeout):
            raise Exception(
                "With --max-retries " + str(max_retries) +
                " use --retry-on-429 or --retry-on-timeout")
        self.max_retries: int = max_retries
        self.retry_on_429: bool = retry_on_429
        self.retry_on_read_timeout: bool = retry_on_read_timeout
        self.time_slot: int = 10


class Page:
    """A class containing the features of one page."""
    def __init__(self) -> None:
        self.label: str = "NA"
        self.id: List[str] = []
        self.ext: List[str] = []
        self.w: int | None = None
        self.h: int | None = None
        self.service_id: List[str | None] = []


# Support functions

def sanitize_label(label: Any, source: str) -> str:
    """Sanitize manifest or canvas labels in 2.0/2.1 manifests."""
    if not isinstance(label, str):
        logging.debug(
            "%s label is not a string: %s", source.capitalize(), str(label))

    if isinstance(label, list):
        label = label[0]

    # "Language may be associated with strings that are intended to be
    # displayed to the user with the following pattern of @value plus the RFC
    # 5646 code in @language, instead of a plain string. This pattern may be
    # used in label"
    if isinstance(label, Dict):
        label = str(label.get("@value"))
        logging.debug("Taking just the first '@value' of %s label", source)

    return str(label)


def sanitize_uri(uri: str) -> str:
    return uri.replace(" ", "%20")


def get_extension(mime_type: str, file_id: str, nc: int) -> str:
    """Return the extension given the MIME type or from the IIIF file name."""
    # Take the extension from the format
    mime_to_extension = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",  # 'image/jpg' is wrong, nevertheless it is used
        "image/tiff": ".tif",
        "image/png": ".png",
        "image/gif": ".gif",
        "image/jp2": ".jp2",
        "application/pdf": ".pdf",
        "image/webp": ".webp"
    }
    ext = mime_to_extension.get(mime_type, "NA")
    if ext == "NA":
        logging.debug(
            "File extension of canvas %s is not correctly defined", str(nc))

    # Try to take the extension from the file name
    if "/default." in file_id:
        ext_from_id = "." + file_id.split(".")[-1]
        if ext != ext_from_id:
            if ext == "NA":
                logging.debug(
                    "File extension of canvas %s is extracted from file ID \
('%s')", str(nc), ext_from_id)
            else:
                logging.debug(
                    "File ID of canvas %s defines an extension ('%s') that is \
different from the format defined one ('%s' => '%s'). '%s' has been taken \
into account", str(nc), ext_from_id, mime_type, ext, ext_from_id)
            ext = ext_from_id

    return ext


def get_default_img_uri(base: str, size: str, extension: str) -> str:
    """Return a default image URI given base, size, and extension."""
    # URI: base/region/size/rotation/quality.extension
    # with region = 'full', rotation = '0', and quality = 'default'
    return base + "/full/" + size + "/0/default" + extension


def match_uri_pattern(uri: str) -> Match[str] | None:
    """Check if a string conforms to the URI template."""
    # "The URI for requesting image information must conform to the following
    # URI template: {scheme}://{server}{/prefix}/{identifier}/{region}/{size}/
    # {rotation}/{quality}.{format}"
    # "The base URI is the URI up to the identifier, but not including the
    # trailing slash character or any of the subsequent parameters."
    pattern = r"(?P<base>.*)\/(?P<region>[a-zA-Z0-9,:.]+)\/" \
        r"(?P<size>[a-zA-Z0-9,!^:]+)\/(?P<rotation>[0-9!.]+)\/" \
        r"(?P<quality>[a-zA-Z]+)\.(?P<format>[a-zA-Z0-9]+)$"
    return match(pattern, uri)


def sanitize_name(title: str) -> str:
    """Sanitize file name in order to avoid errors."""
    max_len = 100
    title = title.replace("\\", " ")
    title = title.replace("/", " ")
    title = title.replace(":", "")
    title = title.replace("*", " ")
    title = title.replace("?", "")
    title = title.replace("\"", "")
    title = title.replace("<", "")
    title = title.replace(">", "")
    title = title.replace("|", " ")
    return title[:max_len]


def first_value(d: Dict[str, Any]) -> Any:
    """Return first value of a dictionary."""
    return next(iter(d.values()))


def debug_check(name: str, to_check: str, expected: str | None = None) -> None:
    """Check if a value has been found or compare it with the expected one."""
    if expected is None:
        if to_check is None or to_check == "NA":
            logging.debug("%s not found", name.capitalize())
    else:
        if to_check != expected:
            logging.debug(
                "Unexpected %s value: %s instead of %s", name, str(to_check),
                str(expected))


def open_json_file(json_file: str, referer: str = "") -> Dict[str, Any]:
    """Check if json file is local or remote and read it."""
    if is_url(json_file):
        response = open_url(json_file, referer)
        if response is not None:
            d = json.loads(response.read().decode("utf-8"))
        else:
            raise Exception("Cannot read remote manifest " + json_file)
    else:
        if os.path.isfile(json_file):
            with open(json_file, encoding="utf8") as f:
                d = json.load(f)
        else:
            raise Exception("Cannot open manifest " + json_file)

    if isinstance(d, Dict):
        return d
    else:
        raise Exception("Cannot decode JSON object from " + json_file)


def print_statistics(downloaded_cnt: int, skipped_cnt: int, failed_cnt: int,
                     total_time: float, total_filesize: int) -> None:
    """Print useful statistics."""
    logging.info("--- Stats ---")
    logging.info("- Downloaded files: %s", str(downloaded_cnt))
    logging.info("- Skipped downloads: %s", str(skipped_cnt))
    logging.info("- Failed downloads: %s", str(failed_cnt))
    logging.info("- Elapsed time: %s s", str(round(total_time)))
    if downloaded_cnt > 0:
        logging.info(
            "- Avg time/file: %s s",
            str(round(total_time / downloaded_cnt, 1)))
        logging.info("- Disc usage: %s kB", str(round(total_filesize / 1000)))
        logging.info(
            "- Avg file size: %s kB",
            str(round(total_filesize / (downloaded_cnt * 1000))))
    logging.info("-------------")


def open_url(url: str, referer: str = "", read_timeout: int = 30,
             retry_options: Retry_Options = Retry_Options()
             ) -> HTTPResponse | None:
    """Open the given URL and return the response."""
    # Create URL request
    headers = {}
    headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) \
AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 \
Edg/138.0.0.0"
    if not referer:
        split_url = urlsplit(url)
        default_referer = split_url.scheme + "://" + split_url.netloc
        headers["Referer"] = default_referer
    else:
        headers["Referer"] = referer
    url_req = Request(url, headers=headers)

    # Create default SSL context
    ctx = create_default_context()

    # Open the URL
    max_attempts = 1 + retry_options.max_retries
    for attempt in range(1, max_attempts + 1):
        retry = False
        try:
            response = urlopen(url_req, timeout=read_timeout, context=ctx)
            if isinstance(response, HTTPResponse):
                return response
            else:
                logging.warning(
                    "Cannot return HTTPResponse object from %s", url)
        except Exception as e1:
            logging.warning("Exception: %s", str(e1))
            # Check for HTTPError (subclass of URLError) and TimeoutError
            if isinstance(e1, URLError):
                # If the SSL certificate verification fails, try disabling it
                if "CERTIFICATE_VERIFY_FAILED" in str(e1.reason):
                    logging.debug("Disabling SSL certificate verification")
                    ctx.check_hostname = False
                    ctx.verify_mode = CERT_NONE
                    try:
                        response = urlopen(
                            url_req, timeout=read_timeout, context=ctx)
                        if isinstance(response, HTTPResponse):
                            return response
                        else:
                            logging.warning(
                                "Cannot return HTTPResponse object from %s",
                                url)
                    except Exception as e2:
                        logging.warning("Exception: %s", str(e2))
                        if isinstance(e2, HTTPError):
                            if retry_options.retry_on_429 and e2.code == 429:
                                retry = True
                        elif isinstance(e2, TimeoutError):
                            if retry_options.retry_on_read_timeout:
                                retry = True
                if isinstance(e1, HTTPError):
                    if retry_options.retry_on_429 and e1.code == 429:
                        retry = True
            elif isinstance(e1, TimeoutError):
                if retry_options.retry_on_read_timeout:
                    retry = True

        # Break out of the retry loop to return None
        if not retry or attempt == max_attempts:
            break

        # Retry with binary exponential backoff (similar to CSMA/CA's DCF with
        # no DIFS, contention window shifted by 1, i.e. [1, 2^k] instead of
        # [0, 2^k - 1], CWmin = 4 and CWmax = 2^(max_retries + 1))
        contention_window = randint(1, pow(2, attempt + 1))
        sleep_time = retry_options.time_slot * contention_window
        logging.warning(
            "Retry %s after %i s (%i of %i)", url, sleep_time, attempt,
            retry_options.max_retries)
        time.sleep(sleep_time)

    # Return None on fail
    return None


def download_file(uri: str, filepath: str, referer: str,
                  retry_options: Retry_Options = Retry_Options()) -> int:
    """Open a connection to a remote file and save it locally."""
    uri = sanitize_uri(uri)
    logging.debug("Downloading %s...", uri)

    # Open connection to remote file
    read_timeout = 30
    res = open_url(uri, referer, read_timeout, retry_options)
    if res is None:
        return -1
    else:
        logging.debug("HTTP status code: %s", str(res.getcode()))

    # Check the response header (file size, MIME type)
    if res.headers["Content-Length"]:
        logging.debug(
            "Remote file size: %s bytes", res.headers["Content-Length"])
    content_type_subtype = res.headers["Content-Type"]
    content_type = content_type_subtype.split('/')[0]
    if content_type not in ("image", "application"):
        logging.warning("Invalid content type (%s)", str(content_type))
        return -1

    # Create the file (binary mode) even when it exists
    with open(filepath, "wb") as file:
        try:
            file.write(res.read())
            # Flush the write buffer to ensure that its content is dumped to
            # the file before calling getsize
            file.flush()
            file_size = os.path.getsize(filepath)
            return file_size
        except Exception as e:
            logging.warning("Exception: %s", str(e))
            os.remove(filepath)
            return -1


def is_url(url: str) -> bool:
    """Check if string is an URL."""
    return url[:4].casefold() == "http"


# Main class

class IIIF_Downloader:
    """A class containing the downloader features: the manifest parameters,
    the download strategy flags and the user configuration."""
    def __init__(self, json_file: str = "", maindir: str = ".",
                 first_page: int = 1, last_page: int = -1, force: bool = False,
                 use_labels: bool = False, all_images: bool = False,
                 width: int | None = 0, referer: str = "",
                 num_threads: int = 1, metadata_json: str = "",
                 no_color: bool = False, make_zip: bool = False,
                 retry_options: Retry_Options = Retry_Options()) -> None:
        # User defined parameters
        self.json_file: str = json_file  # manifest or collection
        self.maindir: str = maindir
        self.firstpage: int = first_page
        self.lastpage: int = last_page
        self.force: bool = force
        self.use_labels: bool = use_labels
        self.all_images: bool = all_images
        self.width: int | None = width  # -w unused: 0 (default); no arg.: None
        self.referer: str = referer
        self.num_threads: int = num_threads
        self.metadata_json: str = metadata_json
        self.no_color: bool = no_color
        if os.getenv("NO_COLOR"):  # no-color.org de-facto standard
            self.no_color = True
        self.make_zip: bool = make_zip
        self.retry_options: Retry_Options = retry_options

        # Manifest parameters
        self.version: int = 0
        self.manifest_label: str = ""
        self.manifest_id: str = ""
        self.pages: list[Page] = []
        self.orig_num_pages: int = 0

        # Download counters
        self.total_filesize: int = 0
        self.downloaded_cnt: int = 0
        self.skipped_cnt: int = 0
        self.failed_cnt: int = 0

        # Download strategy flags, true by default
        # 1. If the service ID is defined in the manifest, try to download the
        # formatted URI with service ID as base and size = 'full' (1a),
        # size = 'max' (1b), or size = '<width>,' (1c).
        self.uri_base_serv_id_full: bool = True
        self.uri_base_serv_id_max: bool = True
        self.uri_base_serv_id_width: bool = True
        # 2. Try to download the image ID as it is written in the manifest, it
        # may be a formatted URI or another type of URI.
        self.uri_img_id: bool = True
        # 3. If the image ID is a formatted URI, try to download it with size
        # changed to 'full' (3a), 'max' (3b), or '<width>,' (3c).
        self.uri_base_b_img_id_full: bool = True
        self.uri_base_b_img_id_max: bool = True
        self.uri_base_b_img_id_width: bool = True
        # 4. Lastly, only if the image ID is not the service ID, try to
        # download the formatted URI with image ID as base and
        # size = 'full' (4a), size = 'max' (4b), or size = '<width>,' (4c).
        self.uri_base_img_id_full: bool = True
        self.uri_base_img_id_max: bool = True
        self.uri_base_img_id_width: bool = True

    def run(self) -> None:
        """Download all the files from a manifest or a collection."""
        # Open json file
        d = open_json_file(self.json_file, self.referer)

        # Check IIIF version
        self.get_iiif_version(d)

        # Check if the input file is a manifest or a collection
        if self.version == 2:
            type_key = "@type"
            type_val_manifest = "sc:Manifest"
            type_val_collection = "sc:Collection"
        else:
            type_key = "type"
            type_val_manifest = "Manifest"
            type_val_collection = "Collection"

        iiif_type = str(d.get(type_key))
        if iiif_type.lower() == type_val_manifest.lower():
            self.download_iiif_files_from_manifest(d)
        elif iiif_type.lower() == type_val_collection.lower():
            self.download_iiif_files_from_collection(d)
        else:
            raise Exception(
                "Not a manifest or a collection of manifests (type: '"
                + str(iiif_type) + "')")

    def download_iiif_files_from_manifest(self, d: Dict[str, Any]) -> None:
        """Download all the files from a manifest."""
        # Parse manifest
        if self.version == 2:
            self.read_iiif_manifest2(d)
        else:
            self.read_iiif_manifest3(d)
        self.orig_num_pages = len(self.pages)

        # Print manifest features
        logging.debug("IIIF version: %s.0", str(self.version))
        logging.debug("Manifest ID: %s", self.manifest_id)
        logging.info("Document title: %s", self.manifest_label)
        logging.debug("Pages: %s", str(len(self.pages)))

        if self.pages:
            # Create subdirectory from manifest label
            subdir = self.maindir + "/" + sanitize_name(self.manifest_label)
            if not os.path.exists(subdir):
                os.mkdir(subdir)
                logging.debug(
                    "%s created in %s", sanitize_name(self.manifest_label),
                    self.maindir)

            # Export json file
            if self.metadata_json:
                self.export_metadata(subdir + "/" + self.metadata_json)

            # Create image sub-list [firstpage, lastpage]
            if self.firstpage != 1 or self.lastpage != -1:
                self.pages = self.pages[self.firstpage - 1:self.lastpage]
                logging.info(
                    "Downloading pages %s-%s from a total of %s",
                    str(self.firstpage), str(self.lastpage),
                    str(self.orig_num_pages))
            # size = 'full' is not part of the 3.0 API standard
            if self.version == 3:
                self.uri_base_serv_id_full = self.uri_base_b_img_id_full = \
                    self.uri_base_img_id_full = False

            # Unset all flags except width-related ones if '-w' has been set
            if self.width != 0:
                self.uri_base_serv_id_full = self.uri_base_serv_id_max = \
                    self.uri_img_id = self.uri_base_b_img_id_full = \
                    self.uri_base_b_img_id_max = self.uri_base_img_id_full = \
                    self.uri_base_img_id_max = False

            # Loop over each page
            start_time = time.time()
            tot_pages = len(self.pages)
            if self.num_threads <= 1:
                for cnt in range(tot_pages):
                    self.download_single_page(cnt, subdir)
            else:
                # First page download separately
                thread_pages_cnt = tot_pages
                offset = 0
                while self.downloaded_cnt == 0 and offset != tot_pages:
                    self.download_single_page(offset, subdir)
                    offset += 1
                thread_pages_cnt -= offset

                # Download remaining pages in parallel
                executor = ThreadPoolExecutor(max_workers=self.num_threads)
                for cnt in range(thread_pages_cnt):
                    executor.submit(
                        self.download_single_page, offset + cnt, subdir)
                executor.shutdown()

            total_time = time.time() - start_time

            # Print some statistics
            print_statistics(
                self.downloaded_cnt, self.skipped_cnt, self.failed_cnt,
                total_time, self.total_filesize)

            # Rename the directory if something was wrong
            if self.failed_cnt > 0:
                err_subdir = self.maindir + "/" + "ERR_" + \
                    sanitize_name(self.manifest_label)
                if os.path.exists(err_subdir):
                    rmtree(err_subdir)
                os.rename(subdir, err_subdir)
                subdir = err_subdir
                logging.error(
                    self.colored_text("Some error with %s", 91),
                    self.manifest_label)

            # Make .zip archive
            if self.make_zip:
                make_archive(subdir, "zip", subdir)
                rmtree(subdir)

    def download_single_page(self, cnt: int, subdir: str) -> None:
        """Download one page given its position in the pages list."""
        page = self.pages[cnt]
        tot_pages = len(self.pages)

        # Print counters and label
        percentage = round((cnt + 1) / tot_pages * 100, 1)
        logging.info(
            "[n.%s/%s; %s%%] Label: %s", str(cnt + self.firstpage),
            str(self.orig_num_pages), str(percentage), page.label)

        # Change the width if the user used '-w <width>'
        if isinstance(self.width, int) and self.width != 0:
            if isinstance(page.w, int) and isinstance(page.h, int):
                page.h = round(self.width / page.w * page.h)
            logging.debug(
                "Width is changed from %s px to %s px", str(page.w),
                str(self.width))
            page.w = self.width

        # Print file dimensions
        logging.debug("Width: %s px", str(page.w))
        logging.debug("Height: %s px", str(page.h))

        # Check if one image ID (or more) was defined in the manifest
        if len(page.id) == 0:
            logging.info("File not available in the manifest")
            return

        # Take just the first file when '--all-images' is not set
        if len(page.id) > 1 and not self.all_images:
            logging.debug(
                "There are %s images for this page, but only the first one is \
downloaded. Use the --all-images option to download everything",
                str(len(page.id)))

            page.id = [page.id[0]]

        # Loop over each image ID (usually one iteration)
        for n, i in enumerate(page.id):
            # Print IDs and file extension
            logging.debug("Image ID: %s", i)
            service_id = page.service_id[n]
            if service_id is not None:
                logging.debug("Service ID: %s", service_id)
            ext = page.ext[n]
            logging.debug("Extension: %s", ext)

            # Create output file name
            if self.use_labels:
                filename = sanitize_name(page.label)
            else:
                filename = "p" + str(cnt + self.firstpage).zfill(3)
            if len(page.id) > 1:
                filename += "_" + str(n + 1)
            filename += ext
            logging.debug("Output file name: %s", filename)
            subdir_filename = subdir + "/" + filename

            # Skip the download if the file exists and '-f' is not set
            if os.path.exists(subdir_filename) and not self.force:
                logging.info(
                    "%s exists, skip. Use the -f option to force overwrite \
the files.", subdir_filename)
                self.skipped_cnt += 1
                continue

            # Try to download the file
            filesize = -1

            uri_base_serv_id = self.uri_base_serv_id_full or \
                self.uri_base_serv_id_max or \
                self.uri_base_serv_id_width
            # Check if a service ID has been defined in the manifest
            if service_id is not None and uri_base_serv_id:
                # 1a. Formatted URI: base = service ID, size = full
                if self.uri_base_serv_id_full:
                    img_uri = get_default_img_uri(service_id, "full", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_serv_id_full = False

                # 1b. Formatted URI: base = service ID, size = max
                if self.uri_base_serv_id_max and filesize <= 0:
                    img_uri = get_default_img_uri(service_id, "max", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_serv_id_max = False

                # 1c. Formatted URI: base = service ID, size = <width>,
                if self.uri_base_serv_id_width and filesize <= 0:
                    # Check Image Information width using service ID
                    if self.width == 0 or self.width is None:
                        self.check_image_information_width(service_id, page)

                    img_uri = get_default_img_uri(
                        service_id, str(page.w) + ",", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_serv_id_width = False

            # 2. Image ID as it is
            if self.uri_img_id and filesize <= 0:
                filesize = download_file(
                    i, subdir_filename, self.referer, self.retry_options)
                if filesize <= 0:
                    logging.debug("Cannot download %s", i)
                    if self.downloaded_cnt == 0:
                        self.uri_img_id = False

            uri_base_b_img_id = self.uri_base_b_img_id_full or \
                self.uri_base_b_img_id_max or \
                self.uri_base_b_img_id_width
            # Check if the image ID is formatted as the URI pattern
            regex_match_id = match_uri_pattern(i)
            if regex_match_id is not None and uri_base_b_img_id:
                id_base = regex_match_id.group("base")
                if service_id != id_base:
                    # 3a. Image ID (formatted URI), size changed to full
                    if self.uri_base_b_img_id_full and filesize <= 0:
                        img_uri = get_default_img_uri(id_base, "full", ext)
                        filesize = download_file(
                            img_uri, subdir_filename, self.referer,
                            self.retry_options)
                        if filesize <= 0:
                            logging.debug("Cannot download %s", img_uri)
                            if self.downloaded_cnt == 0:
                                self.uri_base_b_img_id_full = False

                    # 3b. Image ID (formatted URI), size changed to max
                    if self.uri_base_b_img_id_max and filesize <= 0:
                        img_uri = get_default_img_uri(id_base, "max", ext)
                        filesize = download_file(
                            img_uri, subdir_filename, self.referer,
                            self.retry_options)
                        if filesize <= 0:
                            logging.debug("Cannot download %s", img_uri)
                            if self.downloaded_cnt == 0:
                                self.uri_base_b_img_id_max = False

                    # 3c. Image ID (formatted URI), size changed to <width>,
                    if self.uri_base_b_img_id_width and filesize <= 0:
                        # Check Image Information width using the base of the
                        # image ID
                        if self.width == 0 or self.width is None:
                            self.check_image_information_width(id_base, page)

                        img_uri = get_default_img_uri(
                            id_base, str(page.w) + ",", ext)
                        filesize = download_file(
                            img_uri, subdir_filename, self.referer,
                            self.retry_options)
                        if filesize <= 0:
                            logging.debug("Cannot download %s", img_uri)
                            if self.downloaded_cnt == 0:
                                self.uri_base_b_img_id_width = False

            uri_base_img_id = self.uri_base_img_id_full or \
                self.uri_base_img_id_max or self.uri_base_img_id_width
            # Check if the image ID is different from the service ID
            if i != service_id and uri_base_img_id:
                # 4a. formatted URI, base = image ID, size = full
                if self.uri_base_img_id_full and filesize <= 0:
                    img_uri = get_default_img_uri(i, "full", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_img_id_full = False

                # 4b. formatted URI, base = image ID, size = max
                if self.uri_base_img_id_max and filesize <= 0:
                    img_uri = get_default_img_uri(i, "max", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_img_id_max = False

                # 4c. formatted URI, base = image ID, size = <width>,
                if filesize <= 0:
                    img_uri = get_default_img_uri(i, str(page.w) + ",", ext)
                    filesize = download_file(
                        img_uri, subdir_filename, self.referer,
                        self.retry_options)
                    if filesize <= 0:
                        logging.debug("Cannot download %s", img_uri)
                        if self.downloaded_cnt == 0:
                            self.uri_base_img_id_width = False

            # Print the final message and update the counters
            if filesize <= 0:
                logging.error(
                    self.colored_text("Cannot download page n.%s", 91),
                    str(cnt + self.firstpage))
                self.failed_cnt += 1
            else:
                logging.info(
                    self.colored_text("%s (%s kB) saved in %s", 92), filename,
                    str(round(filesize / 1000)), subdir)
                self.total_filesize += filesize
                self.downloaded_cnt += 1

    def download_iiif_files_from_collection(self, d: Dict[str, Any]) -> None:
        """Download all the files from a collection of manifests."""
        if self.version == 2:
            manifests_key = "manifests"
            id_key = "@id"
        else:
            manifests_key = "items"
            id_key = "id"

        manifests = d.get(manifests_key)
        if manifests:
            logging.info(
                "%s manifests found in the collection", str(len(manifests)))
            for m in manifests:
                manifest_id = m.get(id_key)
                response = open_url(manifest_id, self.referer)
                if response is not None:
                    d = json.loads(response.read().decode("utf-8"))
                    self.download_iiif_files_from_manifest(d)
                    self.pages.clear()
                else:
                    raise Exception(
                        "Cannot read remote manifest " + manifest_id)
        else:
            raise Exception(
                "Cannot find manifests ('" + manifests_key +
                "') in collection")

    def read_iiif_manifest2(self, d: Dict[str, Any]) -> None:
        """Download all the files from a 2.0/2.1 manifest."""
        # - label
        # - @id
        # - sequences:
        #   - canvases:
        #     - label
        #     - width
        #     - height
        #     - images (content):
        #       - resource:
        #         - @id
        #         - format
        #         - service:
        #           - @id

        # Read manifest label
        manifest_label = d.get("label", "NA")
        # "A manifest must have a label"
        debug_check("manifest label ('label')", manifest_label)
        manifest_label = sanitize_label(manifest_label, "manifest")

        # Read manifest ID
        manifest_id = d.get("@id", "NA")
        # "A manifest must have an id"
        debug_check("manifest ID ('@id')", manifest_id)

        # Read first sequence
        sequences = d.get("sequences")
        # "Each manifest must, and is very likely to, have one sequence"
        assert sequences is not None, \
            "Manifest sequences ('sequences') not found" + issue_str
        # [Assumption] One sequence in sequences ("very likely")
        if len(sequences) > 1:
            logging.debug(
                "There are %s sequences in the manifest, but only the first \
is read", str(len(sequences)))
        sequence = sequences[0]
        debug_check("sequence type", sequence.get("@type"), "sc:Sequence")

        # Read all canvases
        canvases = sequence.get("canvases")
        # "Each sequence must have at least one canvas"
        assert canvases is not None, \
            "Canvases ('canvases') not found" + issue_str

        for nc, c in enumerate(canvases):
            debug_check("canvas type", c.get("@type"), "sc:Canvas")

            # "A canvas must have an id"
            debug_check("canvas ID", c.get("@id"))

            # Create an empty Page node
            p = Page()

            # Read label, width and height
            label = c.get("label")
            iiif_w = c.get("width")
            if isinstance(iiif_w, str):
                iiif_w = int(iiif_w)
            iiif_h = c.get("height")
            if isinstance(iiif_h, str):
                iiif_h = int(iiif_h)
            # "Every canvas must have a label to display, and a height and a
            # width as integers"
            debug_check("canvas label", label)
            debug_check("canvas width", iiif_w)
            debug_check("canvas height", iiif_h)
            p.label = sanitize_label(label, "canvas " + str(nc))
            p.w = iiif_w
            p.h = iiif_h

            # Read images
            images = c.get("images")
            if images:
                if len(images) > 1:
                    logging.debug(
                        "There are %s images in canvas %s", str(len(images)),
                        str(nc))

                id_list = []
                ext_list = []
                service_id_list = []
                for img in images:
                    # "All resources must have a type specified [...]
                    # Association of images with their respective canvases is
                    # done via annotations"
                    debug_check(
                        "image type", img.get("@type"), "oa:Annotation")
                    # "Each association of a content resource must have the
                    # motivation field and the value must be “sc:painting”"
                    debug_check(
                        "image motivation", img.get("motivation"),
                        "sc:painting")

                    resource = img.get("resource")
                    # If resource has multiple images (choice), take just the
                    # default one
                    if resource.get("@type") == "oa:Choice":
                        resource = resource.get("default")
                        logging.debug(
                            "The image in canvas %s has multiple choices, but \
only the default one is read", str(nc))

                    iiif_id = resource.get("@id")
                    # "The image must have an @id field"
                    assert iiif_id is not None, \
                        "Image ID ('@id') not found" + issue_str

                    iiif_format = resource.get("format")
                    ext = get_extension(iiif_format, iiif_id, nc)

                    service = resource.get("service")
                    if service is not None:
                        service_id = service.get("@id")
                    else:
                        service_id = None

                    id_list.append(iiif_id)
                    ext_list.append(ext)
                    service_id_list.append(service_id)

                p.id = id_list
                p.ext = ext_list
                p.service_id = service_id_list

            # Append info to info list
            self.pages.append(p)

        self.manifest_label = manifest_label
        self.manifest_id = manifest_id

    def read_iiif_manifest3(self, d: Dict[str, Any]) -> None:
        """Download all the files from a 3.0 manifest."""
        # - label
        # - id
        # - items (type: Canvas):
        #   - label
        #   - items (type: AnnotationPage):
        #     - items (type: Annotation):
        #       - body:
        #         - id
        #         - format
        #         - width
        #         - height
        #         - service:
        #           - @id

        # Read manifest label
        manifest_label = d.get("label", "NA")
        # "A Manifest must have the label property with at least one entry"
        debug_check("Manifest label ('label')", manifest_label)
        if manifest_label != "NA":
            # "The value of the property [label] must be a JSON object"
            assert isinstance(manifest_label, dict), \
                "Manifest label is not a JSON object" + issue_str
            manifest_label = first_value(manifest_label)  # Take first value
            manifest_label = str(manifest_label[0])

        # Read manifest ID
        manifest_id = d.get("id", "NA")
        debug_check("Manifest ID ('id')", manifest_id)

        # Read canvases
        canvases: Any = d.get("items")
        # "A Manifest must have the items property with at least one item"
        assert canvases is not None, \
            "Manifest canvases ('items') not found" + issue_str

        for nc, c in enumerate(canvases):
            debug_check("canvas type", c.get("type"), "Canvas")

            # "Canvases must be identified by a URI"
            debug_check("canvas ID", c.get("id"))

            # Create empty Page node
            p = Page()

            # Read canvas label
            label = c.get("label", "NA")
            if label != "NA":
                # "A Canvas should have the label property [...] The value must
                # be a JSON object"
                assert isinstance(label, dict), \
                    "Canvas label is not a JSON object" + issue_str
                label = first_value(label)  # Take first value
                label = str(label[0])
            p.label = label

            # "A Canvas must have a rectangular aspect ratio"
            debug_check("canvas height", c.get("height"))
            debug_check("canvas width", c.get("width"))

            # Read annotation page
            annotation_page = c.get("items")
            # "A Canvas should have the items property with at least one item.
            # Each item must be an Annotation Page"
            debug_check("annotation page ('items')", annotation_page)
            if annotation_page:
                # [Assumption #1] One annotation page in canvas
                if len(annotation_page) > 1:
                    logging.debug(
                        "There are %s annotation pages in canvas %s, but only \
the first one is read", str(len(annotation_page)), str(nc))
                annotation_page = annotation_page[0]
                debug_check(
                    "annotation page type", annotation_page.get("type"),
                    "AnnotationPage")

                # "Annotation Pages must have the id"
                debug_check("annotation page ID", annotation_page.get("id"))

                # Read annotation
                annotation = annotation_page.get("items")
                # "An Annotation Page should have the items property with at
                # least one item. Each item must be an Annotation"
                debug_check("annotation ('items')", annotation)
                if annotation:
                    # [Assumption #2] One annotation in annotation page
                    if len(annotation) > 1:
                        logging.debug(
                            "There are %s annotation in the annotation page \
of canvas %s, but only the first one is read", str(len(annotation)), str(nc))
                    annotation = annotation[0]
                    debug_check(
                        "annotation type", annotation.get("type"),
                        "Annotation")

                    # "Annotations must have their own HTTP(S) URIs, conveyed
                    # in the id property"
                    debug_check("annotation ID", annotation.get("id"))
                    # Content [...] must be associated by an Annotation that
                    # has the motivation value painting"
                    debug_check(
                        "annotation motivation", annotation.get("motivation"),
                        "painting")

                    # Read body or body.source for "specific resources"
                    body = annotation.get("body")
                    body_type = body.get("type")
                    if body_type == "Image":
                        source = body
                    elif body_type == "SpecificResource":
                        source = body.get("source")
                    else:
                        raise Exception(
                            "Unsupported body type: " + body_type + issue_str)

                    # Read image ID, extension, dimensions and service ID
                    iiif_id = source.get("id")
                    p.id = [iiif_id]
                    iiif_format = source.get("format")
                    p.ext = [get_extension(iiif_format, iiif_id, nc)]
                    iiif_w = source.get("width")
                    if isinstance(iiif_w, str):
                        iiif_w = int(iiif_w)
                    p.w = iiif_w
                    iiif_h = source.get("height")
                    if isinstance(iiif_h, str):
                        iiif_h = int(iiif_h)
                    p.h = iiif_h
                    service = source.get("service")
                    if service is not None:
                        if isinstance(service, list):
                            service = service[0]
                        p.service_id = [service.get("id")]
                        if p.service_id == [None]:
                            # "The @id property may be used in service objects
                            # for backwards compatibility"
                            p.service_id = [service.get("@id")]
                    else:
                        p.service_id = [None]

            # Append info to list
            self.pages.append(p)

        self.manifest_label = manifest_label
        self.manifest_id = manifest_id

    def check_image_information_width(self, path: str, page: Page) -> None:
        """Look for the Image Information from a path, look for the width in it
        and use it instead of the manifest's width if it's bigger."""
        img_information_uri = sanitize_uri(path) + "/info.json"
        try:
            img_information_file = open_json_file(
                img_information_uri, self.referer)
            try:
                img_information_w = img_information_file.get("width")
                if isinstance(img_information_w, int):
                    if page.w is None:
                        page.w = img_information_w
                        logging.debug(
                            "Using Image Information width (%s)",
                            str(img_information_w))
                    else:
                        if img_information_w > page.w:
                            logging.debug(
                                "Using Image Information width (%s) instead \
of the manifest width (%s)", str(img_information_w), str(page.w))
                            page.w = img_information_w
            except Exception as e:
                logging.warning("Exception: %s", str(e))
                logging.debug("'width' not found in %s", img_information_uri)
        except Exception as e:
            logging.warning("Exception: %s", str(e))
            logging.debug(
                "Cannot access info.json file at %s", img_information_uri)

    def get_iiif_version(self, d: Dict[str, Any]) -> None:
        """Check IIIF version from a manifest or a collection."""
        # Get context
        context = d.get("@context")

        # 3.0 API: "The value of the @context property must be either the URI
        # or a JSON array with the URI as the last item"
        if isinstance(context, list):
            context = context[-1]

        if context.endswith("2/context.json"):
            version = 2
        elif context.endswith("3/context.json"):
            version = 3
        else:
            # "The top level resource must have the @context property"
            raise Exception(
                "Unsupported IIIF version (context: " + context + ")")

        self.version = version

    def export_metadata(self, filename: str) -> None:
        """Export document metadata in .json file."""
        metadata = {
            "manifest_label": self.manifest_label,
            "manifest_id": self.manifest_id,
            "pages": [{
                "label": p.label,
                "id": p.id[0] if len(p.id) == 1 else p.id
                } for p in self.pages]
        }

        with open(filename, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=4)

    def colored_text(self, text: str, escape_code: int) -> str:
        """Color text using ANSI color escape codes (red=91, green=92)."""
        if self.no_color:
            return text
        else:
            return "\033[" + str(escape_code) + "m" + text + "\033[0m"


# Main function

def get_pages(pages: str) -> List[int]:
    """Return the first and the last page as integers given one string."""
    if pages != "all":
        # Two positive numbers separated by -
        pattern = r"^(?!0-0)([1-9]\d*)-([1-9]\d*)$"
        if match(pattern, pages):
            first_page, last_page = map(int, pages.split("-"))
            if last_page < first_page:
                raise Exception("Invalid page range (invalid pages)")
        else:
            raise Exception("Invalid page range (invalid format)")
    else:
        first_page, last_page = 1, -1

    return [first_page, last_page]


def set_parser() -> argparse.ArgumentParser:
    """Set parser options."""
    parser_ = argparse.ArgumentParser(add_help=False)

    general = parser_.add_argument_group("General options")
    general.add_argument(
        "-m", metavar="<file>", required=True,
        help="Manifest or collection of manifests (local file or url)")
    general.add_argument(
        "-d", metavar="<path>", default=".",
        help="Output directory")
    general.add_argument(
        "-p", metavar="<first>-<last>", default="all",
        help="Range of pages to download")
    general.add_argument(
        "-w", nargs="?", metavar="<width>", default=0, type=int,
        help="Width of the images; without argument for the width defined in \
the host")
    general.add_argument(
        "-r", metavar="<referer>", help="Referer of the HTTP requests header")
    general.add_argument(
        "-t", metavar="<threads>", default=1, type=int,
        help="Number of threads")
    general.add_argument(
        "-j", metavar="<file>",
        help="Export the document metadata in a .json file")
    general.add_argument(
        "-f", "--force", action="store_true",
        help="Overwrite existing files")
    general.add_argument(
        "-z", "--zip", action="store_true",
        help="Store the downloaded files in a .zip archive")
    general.add_argument(
        "--use-labels", action="store_true",
        help="Name the downloaded files with their labels")
    general.add_argument(
        "--all-images", action="store_true",
        help="Download all the images related to the same page in 2.0/2.1 \
manifests, not just the first one")

    retry = parser_.add_argument_group("Retry options")
    retry.add_argument(
        "--max-retries", metavar="<num>", default=0, type=int,
        help="Maximum number of retries after the first attempt")
    retry.add_argument(
        "--retry-on-429", action="store_true",
        help="Retry on HTTP status code 429 (Too Many Requests)")
    retry.add_argument(
        "--retry-on-timeout", action="store_true",
        help="Retry on HTTP connection read timeout")

    output = parser_.add_argument_group("Output options")
    output.add_argument(
        "-v", "--verbose", default=logging.INFO, action="store_const",
        dest="logging_level", const=logging.DEBUG,
        help="Print more information about what is happening")
    output.add_argument(
        "-q", "--quiet", default=logging.INFO, action="store_const",
        dest="logging_level", const=logging.ERROR,
        help="Activate quiet mode and print only error messages")
    output.add_argument(
        "--no-color", action="store_true",
        help="Disable all color in the output")

    other = parser_.add_argument_group("Other options")
    other.add_argument(
        "-h", "--help", action="help", help="Print this help message and exit")
    other.add_argument(
        "-V", "--version", action="version",
        version="IIIF Downloader " + str(__version__),
        help="Print the version number and exit")

    return parser_


if __name__ == "__main__":
    # Configure parser for user defined command line options
    parser = set_parser()
    parser_args = vars(parser.parse_args())

    # Configure logger with user defined logging level
    logging.basicConfig(
        level=parser_args["logging_level"], format="%(message)s")

    # Create IIIF Downloader class
    firstpage, lastpage = get_pages(parser_args["p"])
    downloader = IIIF_Downloader(
        parser_args["m"], parser_args["d"], firstpage, lastpage,
        parser_args["force"], parser_args["use_labels"],
        parser_args["all_images"], parser_args["w"], parser_args["r"],
        parser_args["t"], parser_args["j"], parser_args["no_color"],
        parser_args["zip"], Retry_Options(
            parser_args["max_retries"], parser_args["retry_on_429"],
            parser_args["retry_on_timeout"]))

    # Run IIIF Downloader
    downloader.run()

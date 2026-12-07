import iiif_downloader
import logging
from tkinter import Tk, Menu, Toplevel, StringVar, IntVar, PhotoImage
from tkinter import ttk
from tkinter import Event, Misc
import tkinter.filedialog as tkfile
import tkinter.messagebox as tkmsgbox
import threading
from time import sleep
from os.path import dirname, realpath


class GUI:
    def __init__(self, w: Tk) -> None:
        # Custom styles
        ttk.Style().configure("TRadiobutton", padding=(0, 0, 10, 0))
        ttk.Style().configure("WithEntry.TRadiobutton", padding=(0, 0, 5, 0))
        ttk.Style().configure("TCheckbutton", padding=(0, 0, 5, 0))
        ttk.Style().configure("TButton", margins=(10, 0, 10, 0))

        # Window
        self.window = w
        self.window.title("IIIF Downloader")
        icon = PhotoImage(file=dirname(realpath(__file__)) + "/icon.png")
        self.window.iconphoto(True, icon)
        self.window.resizable(True, False)  # block vertical resizing
        self.window.bind("<Return>", self.bindEnter)  # bind Return key to run

        # Menu
        self.menu = Menu(self.window)
        self.window.configure(menu=self.menu)
        menu2 = Menu(self.menu, tearoff=0)
        self.menu.add_cascade(label='Help', menu=menu2)
        menu2.add_command(label='About', command=self.about)

        frame = ttk.Frame(master=self.window)
        frame.columnconfigure(index=1, weight=1)

        # Manifest
        self.manifest_radio = StringVar()
        self.manifest_url = StringVar()
        self.manifest_url.trace_add('write', self.checkAntenati)
        self.manifest_file = StringVar()

        lbl_manifest = ttk.Label(master=frame, text="Manifest path")
        lbl_manifest.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        manifest_frame = ttk.Frame(master=frame)
        manifest_frame.grid(row=0, column=1, padx=10, pady=5, sticky="ew")
        manifest_frame.columnconfigure(index=1, weight=1)

        self.ent_manifest_url = ttk.Entry(
            master=manifest_frame, textvariable=self.manifest_url)
        self.ent_manifest_file = ttk.Entry(
            master=manifest_frame, textvariable=self.manifest_file)
        self.btn2_manifest = ttk.Button(
            master=manifest_frame, text='Browse', command=self.browse_manifest)
        btn_manifest_url = ttk.Radiobutton(
            master=manifest_frame, text="URL", variable=self.manifest_radio,
            value="url", command=self.enableManifestURLEntry,
            style="WithEntry.TRadiobutton")
        btn_manifest_url.invoke()  # url radio button set by default
        btn_manifest_url.grid(row=0, column=0, sticky="w")
        self.ent_manifest_url.grid(row=0, column=1, columnspan=2, sticky="ew")
        btn_manifest_file = ttk.Radiobutton(
            master=manifest_frame, text="File", variable=self.manifest_radio,
            value="file", command=self.enableManifestFileEntry)
        btn_manifest_file.grid(row=1, column=0, sticky="w")
        self.ent_manifest_file.grid(row=1, column=1, sticky="ew")
        self.btn2_manifest.grid(row=1, column=2, padx=(5, 0))

        # Output folder
        self.path = StringVar()

        lbl_path = ttk.Label(master=frame, text="Destination folder")
        lbl_path.grid(row=2, column=0, padx=10, pady=5, sticky="w")
        path_frame = ttk.Frame(master=frame)
        path_frame.grid(row=2, column=1, padx=10, pady=5, sticky="ew")
        path_frame.columnconfigure(index=0, weight=1)

        ent_path = ttk.Entry(master=path_frame, textvariable=self.path)
        btn_browse = ttk.Button(
            master=path_frame, text='Browse', command=self.browse_path)
        ent_path.grid(row=0, column=0, sticky="ew")
        btn_browse.grid(row=0, column=1, padx=(5, 0))

        # Pages
        self.pages_radio = StringVar()
        self.pages_range = StringVar()

        lbl_pages = ttk.Label(master=frame, text="Pages")
        lbl_pages.grid(row=3, column=0, padx=10, pady=5, sticky="w")
        pages_frame = ttk.Frame(master=frame)
        pages_frame.grid(row=3, column=1, padx=10, pady=5, sticky="w")

        ent_pages = ttk.Entry(
            master=pages_frame, textvariable=self.pages_range, width=5)
        btn_all_pages = ttk.Radiobutton(
            master=pages_frame, text="All", variable=self.pages_radio,
            value="all", command=lambda: self.disableEntry(ent_pages))
        btn_all_pages.invoke()  # all pages button set by default
        btn_range_pages = ttk.Radiobutton(
            master=pages_frame, text="Range", variable=self.pages_radio,
            value="range", command=lambda: self.enableEntry(ent_pages),
            style="WithEntry.TRadiobutton")
        btn_all_pages.pack(side="left")
        btn_range_pages.pack(side="left")
        ent_pages.pack(side="left")

        # Width
        self.width_radio = StringVar()
        self.custom_width = StringVar()

        lbl_width = ttk.Label(master=frame, text="Images width")
        lbl_width.grid(row=4, column=0, padx=10, pady=5, sticky="w")
        width_frame = ttk.Frame(master=frame)
        width_frame.grid(row=4, column=1, padx=10, pady=5, sticky="w")

        ent_width = ttk.Entry(
            master=width_frame, textvariable=self.custom_width, width=5)
        btn_highest_width = ttk.Radiobutton(
            master=width_frame, text="Highest", variable=self.width_radio,
            value="highest", command=lambda: self.disableEntry(ent_width))
        btn_highest_width.invoke()  # highest width button set by default
        btn_host_width = ttk.Radiobutton(
            master=width_frame, text="Website-defined",
            variable=self.width_radio, value="host",
            command=lambda: self.disableEntry(ent_width))
        btn_custom_width = ttk.Radiobutton(
            master=width_frame, text="Custom", variable=self.width_radio,
            value="custom", command=lambda: self.enableEntry(ent_width),
            style="WithEntry.TRadiobutton")
        btn_highest_width.pack(side="left")
        btn_host_width.pack(side="left")
        btn_custom_width.pack(side="left")
        ent_width.pack(side="left")

        # Threads
        self.threads = StringVar(value="1")

        lbl_threads = ttk.Label(master=frame, text="Threads (max: 64)")
        lbl_threads.grid(row=5, column=0, padx=10, pady=5, sticky="w")
        box_threads = ttk.Spinbox(
            master=frame, from_=1, to=64, textvariable=self.threads, width=5)
        vcmd_threads = (frame.register(self.validateThreads), "%P")
        box_threads.configure(validate="key", validatecommand=vcmd_threads)
        box_threads.grid(row=5, column=1, padx=10, pady=5, sticky="w")

        # Referer
        self.referer_radio = StringVar()
        self.referer = StringVar()

        lbl_referer = ttk.Label(master=frame, text="HTTP referer")
        lbl_referer.grid(row=6, column=0, padx=10, pady=5, sticky="w")
        referer_frame = ttk.Frame(master=frame)
        referer_frame.grid(row=6, column=1, padx=10, pady=5, sticky="ew")

        ent_referer = ttk.Entry(
            master=referer_frame, textvariable=self.referer)
        self.btn_default_referer = ttk.Radiobutton(
            master=referer_frame, text="Default", variable=self.referer_radio,
            value="default", command=lambda: self.disableEntry(ent_referer))
        self.btn_default_referer.invoke()  # default referer button set
        self.btn_custom_referer = ttk.Radiobutton(
            master=referer_frame, text="Custom", variable=self.referer_radio,
            value="custom", command=lambda: self.enableEntry(ent_referer),
            style="WithEntry.TRadiobutton")
        self.btn_default_referer.pack(side="left")
        self.btn_custom_referer.pack(side="left")
        ent_referer.pack(fill="x")

        # Retry options
        retry_frame = ttk.LabelFrame(master=frame, text='Retry options')
        retry_frame.grid(
            row=11, column=0, columnspan=2, padx=10, pady=5, sticky="ew")

        self.ret_429 = IntVar()
        self.ret_timeout = IntVar()
        self.max_retries = StringVar(value="0")

        lbl_ret_ev = ttk.Label(master=retry_frame, text="Event")
        ret_ev_frame = ttk.Frame(master=retry_frame)
        self.cbtn_ret_429 = ttk.Checkbutton(
            ret_ev_frame, onvalue=1, offvalue=0, text="429 response",
            variable=self.ret_429, command=self.enableRetrySpinbox)
        self.cbtn_ret_timeout = ttk.Checkbutton(
            ret_ev_frame, onvalue=1, offvalue=0, text="Read timeout",
            variable=self.ret_timeout, command=self.enableRetrySpinbox)
        lbl_ret_max = ttk.Label(master=retry_frame, text="Max retries")
        self.box_ret_max = ttk.Spinbox(
            master=retry_frame, from_=0, to=9999,
            textvariable=self.max_retries, width=5)
        self.box_ret_max.configure(state="disabled")
        vcmd_ret_max = (frame.register(self.validateMaxRetries), "%P")
        self.box_ret_max.configure(
           validate="key", validatecommand=vcmd_ret_max)
        lbl_ret_ev.grid(row=0, column=0, padx=10, pady=5, sticky="w")
        ret_ev_frame.grid(row=0, column=1, padx=10, pady=5, sticky="w")
        self.cbtn_ret_429.pack(side="left")
        self.cbtn_ret_timeout.pack(side="left")
        lbl_ret_max.grid(row=1, column=0, padx=10, pady=5, sticky="w")
        self.box_ret_max.grid(row=1, column=1, padx=10, pady=5, sticky="w")

        # Overwrite check button
        self.force = IntVar()

        cbtn_force = ttk.Checkbutton(
            master=frame, variable=self.force, onvalue=1, offvalue=0,
            text="Overwrite existing files")
        cbtn_force.grid(
            row=7, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        # Use labels check button
        self.uselabels = IntVar()

        cbtn_uselabels = ttk.Checkbutton(
            master=frame, variable=self.uselabels, onvalue=1, offvalue=0,
            text="Use manifest labels as file names")
        cbtn_uselabels.grid(
            row=8, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        # All images check button
        self.allimages = IntVar()

        cbtn_allimages = ttk.Checkbutton(
            master=frame, variable=self.allimages, onvalue=1, offvalue=0,
            text="Download all files in multiple files canvases")
        cbtn_allimages.grid(
            row=9, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        # Zip archive check button
        self.makezip = IntVar()

        cbtn_makezip = ttk.Checkbutton(
            master=frame, variable=self.makezip, onvalue=1, offvalue=0,
            text="Store the downloaded files in a .zip archive")
        cbtn_makezip.grid(
            row=10, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        # Log file check button
        self.log = IntVar()
        self.log_file = StringVar(value="iiif_downloader.log")

        log_frame = ttk.Frame(master=frame)
        log_frame.grid(
            row=12, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        self.cbtn_log = ttk.Checkbutton(
            master=log_frame, variable=self.log, onvalue=1, offvalue=0,
            text="Save log file", command=self.enableLogEntry)
        self.ent_log = ttk.Entry(master=log_frame, textvariable=self.log_file)
        self.ent_log.configure(state="disabled")
        self.cbtn_log.pack(side="left")
        self.ent_log.pack(fill="x")

        # Download button
        self.btn_download = ttk.Button(
            master=frame, text="Download document", command=self.run)
        self.btn_download.grid(row=13, column=0, columnspan=2, padx=0, pady=5)

        # Progress bar
        progress_bar_frame = ttk.Frame(master=frame)
        progress_bar_frame.grid(
            row=14, column=0, columnspan=2, padx=10, pady=5, sticky="ew")
        self.progress_bar = ttk.Progressbar(
            master=progress_bar_frame, orient="horizontal", mode="determinate")
        self.lbl_progress_bar = ttk.Label(
            master=progress_bar_frame, width=7, anchor="e", text="0.0%")
        self.lbl_progress_bar.pack(side="right")
        self.progress_bar.pack(fill="x")

        # Pack the frame in the window, as small as possible, responsive on x
        frame.pack(fill="x")

        # Finally, create downloader and thread_downloader attributes as None
        self.downloader: None | iiif_downloader.IIIF_Downloader = None
        self.thread_downloader: None | threading.Thread = None

    def about(self) -> None:
        txt = "IIIF Downloader " + str(iiif_downloader.__version__) + "\n"
        txt += "Copyright (C) 2026 Claudio Martino\n"
        txt += "github.com/ClaudioMartino/IIIF-Downloader"
        new_window = Toplevel()
        new_window.title("About")
        new_window.resizable(False, False)
        ttk.Label(new_window, text=txt).pack(padx=10, pady=5)

    def browse_path(self) -> None:
        selected_path = tkfile.askdirectory()
        if selected_path:
            self.path.set(selected_path)

    def browse_manifest(self) -> None:
        filepath = tkfile.askopenfilename(
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")]
        )
        if filepath:
            self.manifest_file.set(filepath)

    def enableManifestURLEntry(self) -> None:
        self.ent_manifest_url.configure(state="normal")
        self.ent_manifest_url.update()
        self.ent_manifest_file.configure(state="disabled")
        self.ent_manifest_file.update()
        self.btn2_manifest.configure(state="disabled")

    def enableManifestFileEntry(self) -> None:
        self.ent_manifest_file.configure(state="normal")
        self.ent_manifest_file.update()
        self.ent_manifest_url.configure(state="disabled")
        self.ent_manifest_url.update()
        self.btn2_manifest.configure(state="normal")

    # trace_add callback functions have 3 args (var, index, mode), not needed
    def checkAntenati(self, _: str, __: str, ___: str) -> None:
        if "dam-antenati.cultura.gov.it" in self.manifest_url.get():
            self.btn_custom_referer.invoke()
            self.referer.set("https://antenati.cultura.gov.it/")

    def enableEntry(self, entry: ttk.Entry) -> None:
        entry.configure(state="normal")
        entry.update()

    def disableEntry(self, entry: ttk.Entry) -> None:
        entry.configure(state="disabled")
        entry.update()

    def enableLogEntry(self) -> None:
        if self.log.get() == 1:
            self.ent_log.configure(state="normal")
            self.ent_log.update()
        elif self.log.get() == 0:
            self.ent_log.configure(state="disabled")
            self.ent_log.update()

    def enableRetrySpinbox(self) -> None:
        if self.ret_429.get() == 1 or self.ret_timeout.get() == 1:
            self.box_ret_max.configure(state="normal")
            self.box_ret_max.update()
        elif self.ret_429.get() == 0 and self.ret_timeout.get() == 0:
            self.box_ret_max.configure(state="disabled")
            self.box_ret_max.update()
            self.max_retries.set("0")

    def validateThreads(self, user_input: str) -> bool:
        if user_input.isdigit():
            if int(user_input) not in range(1, 64+1):
                return False
            return True
        elif user_input == "":
            # We accept temporarily an emtpy string and check later
            return True
        else:
            return False

    def validateMaxRetries(self, user_input: str) -> bool:
        if user_input.isdigit():
            if int(user_input) < 0:
                return False
            return True
        elif user_input == "":
            # We accept temporarily an emtpy string and check later
            return True
        else:
            return False

    # bind callback functions have 1 argument (event), not needed
    def bindEnter(self, _: 'Event[Misc]') -> None:
        self.run()

    def check_downloader_thread(self) -> None:
        if self.downloader is not None:
            while True:
                sleep(0.5)

                # Update progress bar
                tot_pages = len(self.downloader.pages)
                if tot_pages != 0:
                    tot_cnt = self.downloader.downloaded_cnt + \
                        self.downloader.skipped_cnt + \
                        self.downloader.failed_cnt
                    self.progress_bar.configure(
                        value=round(tot_cnt / tot_pages * 100, 1))
                    self.lbl_progress_bar.configure(
                        text=str(self.progress_bar["value"]) + "%")

                # Enable download button
                if self.thread_downloader is not None:
                    if not self.thread_downloader.is_alive():
                        self.btn_download.configure(state="normal")
                        break

    def read_and_check_values(self) -> None:
        # Read all values
        manifest_radio = self.manifest_radio.get()
        manifest_url = self.manifest_url.get()
        manifest_file = self.manifest_file.get()

        path_value = self.path.get()

        pages_radio_value = self.pages_radio.get()
        pages_range_value = self.pages_range.get()

        force_value = bool(self.force.get())
        uselabels_value = bool(self.uselabels.get())
        allimages_value = bool(self.allimages.get())
        makezip_value = bool(self.makezip.get())

        referer_radio_value = self.referer_radio.get()
        referer_value = self.referer.get()

        width_radio_value = self.width_radio.get()
        custom_width_value = self.custom_width.get()

        threads_value = self.threads.get()

        max_retries_value = self.max_retries.get()
        ret_429_value = bool(self.ret_429.get())
        ret_timeout_value = bool(self.ret_timeout.get())

        log_value = bool(self.log.get())
        log_file_value = self.log_file.get()

        # Check values
        manifest = ""
        if manifest_radio == "url":
            if iiif_downloader.is_url(manifest_url):
                manifest = manifest_url
            else:
                raise Exception('Please enter a valid manifest URL.')
        elif manifest_radio == "file":
            manifest = manifest_file
        if len(manifest) == 0:
            raise Exception('Please enter a manifest.')

        if len(path_value) == 0:
            raise Exception('Please enter a destination folder.')

        pages_range = ""
        if pages_radio_value == "all":
            pages_range = "all"
        elif pages_radio_value == "range":
            pages_range = pages_range_value
        firstpage, lastpage = iiif_downloader.get_pages(pages_range)

        width: int | None = 0
        if width_radio_value == "host":
            width = None
        elif width_radio_value == "custom":
            if custom_width_value.isdigit():
                width = int(custom_width_value)
            else:
                raise Exception('Please enter a valid width.')

        threads = 1
        if threads_value == "":
            raise Exception('Please enter a thread number.')
        else:
            threads = int(threads_value)

        max_retries = 0
        if max_retries_value == "":
            raise Exception('Please enter a max retries number.')
        else:
            max_retries = int(max_retries_value)

        referer = ""
        if referer_radio_value == "custom":
            if len(referer_value) == 0:
                raise Exception('Please enter an HTTP referer.')
            elif not iiif_downloader.is_url(referer_value):
                raise Exception('Please enter a valid HTTP referer.')
            else:
                referer = referer_value

        rootLogger = logging.getLogger()
        rootLogger.setLevel(logging.DEBUG)
        rootLogger.handlers.clear()  # delete all previous handlers
        logFormatter = logging.Formatter("%(message)s")
        # When the root logger has no handlers, basicConfig() is called.
        # We might as well create a StreamHandler for the console.
        consoleHandler = logging.StreamHandler()
        consoleHandler.setFormatter(logFormatter)
        consoleHandler.setLevel(logging.DEBUG)
        rootLogger.addHandler(consoleHandler)
        if log_value:
            if len(log_file_value) == 0:
                raise Exception('Please enter a valid log file name.')
            else:
                fileHandler = logging.FileHandler(
                    path_value + "/" + log_file_value)
                fileHandler.setFormatter(logFormatter)
                fileHandler.setLevel(logging.DEBUG)
                rootLogger.addHandler(fileHandler)

        # Set up downloader
        if self.downloader is not None:
            self.downloader.json_file = manifest
            self.downloader.maindir = path_value
            self.downloader.firstpage = firstpage
            self.downloader.lastpage = lastpage
            self.downloader.force = force_value
            self.downloader.use_labels = uselabels_value
            self.downloader.all_images = allimages_value
            self.downloader.referer = referer
            self.downloader.num_threads = threads
            self.downloader.width = width  # -w unused: 0; -w without arg: None
            self.downloader.no_color = True
            self.downloader.make_zip = makezip_value
            self.downloader.retry_options = iiif_downloader.Retry_Options(
                max_retries, ret_429_value, ret_timeout_value)

    def run(self) -> None:
        try:
            # Read values and save them in downloader
            self.downloader = iiif_downloader.IIIF_Downloader()
            self.read_and_check_values()
        except Exception as e:
            self.handle_error(str(e))
        else:
            # If the downloader has been configured, disable download button
            self.btn_download.configure(state="disabled")

            # Run downloader in daemonic thread
            self.thread_downloader = threading.Thread(
                target=self.run_downloader, daemon=True)
            self.thread_downloader.start()

            # Update progress bar and enable download button in thread
            thread_button = threading.Thread(
                target=self.check_downloader_thread, daemon=True)
            thread_button.start()

    def run_downloader(self) -> None:
        # Child thread exceptions cannot be caught in parent, it is done here
        try:
            if self.downloader is not None:
                self.downloader.run()
        except Exception as e:
            self.handle_error(str(e))

    def handle_error(self, error_msg: str) -> None:
        tkmsgbox.showwarning(title="Error", message="Error", detail=error_msg)
        self.btn_download.configure(state="normal")


if __name__ == '__main__':
    window = Tk()
    gui = GUI(window)

    window.mainloop()

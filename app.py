import datetime
import os
import shutil
import logging
import asyncio
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, simpledialog
from TemplateManager import TemplateManager 
from PDFFileCompressor import PDFCompressor
from PDFFileProcessor import PDFFileProcessor  
from S3Uploader import uploading_to_s3  
from PDFMergeProcessor import PDFMergeProcessor
from dotenv import load_dotenv
import threading
import socket
import boto3
import webbrowser
import ray
from customtkinter import *

load_dotenv()

S3_BUCKET_NAME = os.getenv("S3_BUCKET_NAME")
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AWS_REGION = os.getenv("AWS_REGION")
S3_URI = os.getenv("S3_URI")
URI = os.getenv("URI")


class ToolTip:
    """Creates a tooltip for a given widget."""
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tooltip_window = None
        self.widget.bind("<Enter>", self.show_tooltip)
        self.widget.bind("<Leave>", self.hide_tooltip)

    def show_tooltip(self, event=None):
        if self.tooltip_window is not None:
            return
        x = self.widget.winfo_rootx() + 150
        y = self.widget.winfo_rooty() + 10
        self.tooltip_window = tk.Toplevel(self.widget)
        self.tooltip_window.wm_overrideredirect(True)
        self.tooltip_window.wm_geometry(f"+{x}+{y}")
        label = tk.Label(self.tooltip_window, text=self.text, background="yellow", relief="solid", borderwidth=1)
        label.pack()

    def hide_tooltip(self, event=None):
        if self.tooltip_window:
            self.tooltip_window.destroy()
            self.tooltip_window = None

class TextHandler(logging.Handler):
    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record)
        self.text_widget.configure(state='normal') 
        self.text_widget.insert(tk.END, msg + '\n')  
        self.text_widget.configure(state='disabled')  
        self.text_widget.yview(tk.END) 

class App:
    def __init__(self, root):
        self.root = root
        self.root.title("PDF Generator Tool")
        self.root.geometry("1200x700")

        # S3 Credentials
        self.s3_bucket_name = os.getenv("S3_BUCKET_NAME")
        self.aws_access_key_id = os.getenv("AWS_ACCESS_KEY_ID")
        self.aws_secret_access_key = os.getenv("AWS_SECRET_ACCESS_KEY")
        self.aws_region = os.getenv("AWS_REGION")
        self.s3_uri = os.getenv("S3_URI")

        # S3 Client
        self.s3_client = boto3.client('s3', aws_access_key_id=self.aws_access_key_id, aws_secret_access_key=self.aws_secret_access_key, region_name=self.aws_region)

        desktop_typst_path = os.path.join(os.path.expanduser("~"), "Desktop", "TYPST")
        self.output_dir = os.path.join(desktop_typst_path, "OUTPUT")
        os.makedirs(self.output_dir, exist_ok=True)
        self.failed_files_dir = os.path.join(desktop_typst_path, "FAILED_FILES")
        self.data_file = None
        self.template_dir = None
        self.images_dir = None
        self.s3_folder_url = None
        self.info_log = os.path.join(desktop_typst_path, "info.log")
        self.error_log = os.path.join(desktop_typst_path, "error.log")

        # Flags for pause, resume, stop functionality
        self.is_disabled = True
        self.is_enabled = False
        self.is_paused = asyncio.Event()
        self.is_stopped = asyncio.Event()
        self.is_running = asyncio.Event()

        self.create_widgets()
        self.configure_logging()
        self.configure_logging_file(self.info_log, self.error_log)
    
    def create_widgets(self):
        # Colors
        color1 = '#020f12'
        color2 = '#05d7ff'
        blue2 = '#05d7cc'
        color3 = '#e1ad01'
        black = 'BLACK'
        orange = '#FF5733'
        amberyellow = '#FFBF00'
        yellowFolder = '#fdde6c'
        redorange = '#FF4433'

        # === Main Container Frame ===
        main_frame = tk.Frame(self.root, bg=color1)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # === Top 3 Frames Side-by-Side ===
        frame1 = tk.Frame(main_frame, bd=2, relief=tk.SOLID, bg=color1)
        frame1.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        frame2 = tk.Frame(main_frame, bd=2, relief=tk.SOLID, bg=color1)
        frame2.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        frame3 = tk.Frame(main_frame, bd=2, relief=tk.SOLID, bg=color1)
        frame3.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        # === Labels for Frames ===
        tk.Label(frame1, text="File Selection", bg=color1, fg='white').pack(pady=5)
        tk.Label(frame2, text="Processing Actions", bg=color1, fg='white').pack(pady=5)
        tk.Label(frame3, text="Control Actions", bg=color1, fg='white').pack(pady=5)

        # === Below Top Frames - Frame 4 & Frame 5 ===
        bottom_frame = tk.Frame(self.root, bg=color1)
        bottom_frame.pack(fill=tk.X, padx=10, pady=5)

        frame4 = tk.Frame(main_frame, bd=2, relief=tk.SOLID, bg=color1)
        frame4.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        frame5 = tk.Frame(main_frame, bd=2, relief=tk.SOLID, bg=color1)
        frame5.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        # === Frame 6 (State Frame) ===
        frame6 = tk.Frame(self.root, bd=2, relief=tk.SOLID, bg=color1)
        frame6.pack(fill=tk.X, padx=10, pady=5)

        # === Frame 7 (Display/Log Frame) ===
        frame7 = tk.Frame(self.root, bd=2, relief=tk.SOLID, bg=color1)
        frame7.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # === File Selection Buttons with Labels ===
        self.data_file_btn = self.create_labeled_button(frame1, "Select File:", "Select File", yellowFolder, self.select_data_file)
        self.template_dir_btn = self.create_labeled_button(frame1, "Template Folder:", "Template Directory", yellowFolder, self.select_template_dir)
        self.image_dir_btn = self.create_labeled_button(frame1, "Image Folder:", "Image Directory", yellowFolder, self.select_images_dir)

        # === Processing Buttons ===
        self.pdf_process_btn = self.create_button(frame2, "Generate PDF Files", color2, self.process_files)
        self.pdf_compress_btn = self.create_button(frame2, "Compress PDF Files", color2, self.compress_pdfs)
        self.merge_btn = self.create_button(frame2, "Merge PDFs", color2, self.merge_pdfs)
        self.upload_btn = self.create_button(frame2, "Upload to S3", color2, self.prompt_s3_folder)

        # === Control Buttons ===
        self.enable_disable_btn = self.create_button(frame3, "ENABLE", '#50C878', self.toggle_protected_unprotected_pdf)
        self.pause_resume_btn = self.create_button(frame3, "Pause", orange, self.toggle_pause_resume)
        self.stop_btn = self.create_button(frame3, "Stop", redorange, self.stop_processing)
        self.exit_btn = self.create_button(frame3, "Quit", redorange, self.exit)

        # === Batch Size Inputs (Frame 4) ===
        tk.Label(frame4, text="Batch Size Settings", bg=color1, fg='white').pack(pady=5)
        self.pdf_batch_size_var = tk.StringVar(value="500")
        self.merge_batch_size_var = tk.StringVar(value="1000")

        input_frame = tk.Frame(frame4, bg=color1)
        input_frame.pack(pady=5)

        ttk.Label(input_frame, text="PDF Batch Size:", foreground="white", background=color1).grid(row=0, column=0, padx=10, pady=5)
        self.pdf_batch_size_input = ttk.Entry(input_frame, textvariable=self.pdf_batch_size_var, width=20)
        self.pdf_batch_size_input.grid(row=0, column=1, padx=10, pady=5)

        ttk.Label(input_frame, text="Merge Batch Size:", foreground="white", background=color1).grid(row=1, column=0, padx=10, pady=5)
        self.merge_batch_size_input = ttk.Entry(input_frame, textvariable=self.merge_batch_size_var, width=20)
        self.merge_batch_size_input.grid(row=1, column=1, padx=10, pady=5)

        # === State Display ===
        self.status_var = tk.StringVar()
        self.status_var.set("Status: Ready")
        status_bar = ttk.Label(frame6, textvariable=self.status_var, anchor="w", background="#f0f0f0", relief="sunken", padding=5)
        status_bar.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # === Log Display ===
        self.log_text = tk.Text(frame7, height=10)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Tooltips for better UX
        ToolTip(self.pdf_process_btn, "Generates the PDF files.")
        ToolTip(self.merge_btn, "Merge the processed PDF files.")
        ToolTip(self.upload_btn, "Upload the processed files to AWS S3.")
        ToolTip(self.data_file_btn, "Select the data file containing processing information.")
        ToolTip(self.template_dir_btn, "Choose the directory containing TYPST templates.")
        ToolTip(self.image_dir_btn, "Select the directory containing image files for processing.")
        ToolTip(self.pdf_compress_btn, "Compress generated PDF files to reduce size.")
        ToolTip(self.enable_disable_btn, "Enable or disable password-protected PDFs.")
        ToolTip(self.pause_resume_btn, "Pause or resume the processing.")
        ToolTip(self.stop_btn, "Stop the process immediately.")
        ToolTip(self.exit_btn, "Quit the application.")
        ToolTip(self.pdf_batch_size_input, "Enter the number of PDFs to process in each batch.")
        ToolTip(self.merge_batch_size_input, "Enter the number of files to merge in each batch.")

        tk.Label(frame5, text="Download Sample Files", bg=color1, fg='white').pack(pady=5)

        # Dropdowns
        self.client_var = tk.StringVar()
        self.notices_listbox = tk.Listbox(frame5, selectmode=tk.MULTIPLE, height=10,)
        self.notices_listbox.pack(pady=5)

        self.client_dropdown = ttk.Combobox(frame5, textvariable=self.client_var, state='readonly')
        self.client_dropdown['values'] = ['IIFL', 'CAPRI', 'CIHL', 'ACRE', 'AD']
        self.client_dropdown.pack(pady=5)
        self.client_dropdown.bind("<<ComboboxSelected>>", self.load_notices)

        # Download Button
        self.download_folder_btn = tk.Button(frame5, text="Download Selected ZIPs", command=self.download_multiple_zips)
        self.download_folder_btn.pack(pady=5)

        # Text Field for Download Link
        self.link_text = tk.Text(frame5, height=10, width=50)
        self.link_text.pack(pady=5)
        self.link_text.config(state=tk.DISABLED)

    def load_notices(self, event):
        client = self.client_var.get()

        if client == 'IIFL':
            notices = ['Auction', 'Branch_Shifting', 'MTM']
        elif client == 'CAPRI':
            notices = ['MTM', 'Loan_recall_Notice', 'Low_purity']
        elif client == 'CIHL':
            notices = ['Over_Due', 'Bouncing_Notice']
        elif client == 'ACRE':
            notices = ['JCF_Notice', 'Poonawalla_Notice']
        elif client == 'AD':
            notices = ['AD_Template']
        else:
            notices = []

        for notice in notices:
            self.notices_listbox.insert(tk.END, notice)

    def download_multiple_zips(self):
        client = self.client_var.get()
        selected_notices = [self.notices_listbox.get(i) for i in self.notices_listbox.curselection()]

        if not client or not selected_notices:
            messagebox.showwarning("Warning", "Please select a client and at least one notice.")
            return

        self.link_text.config(state=tk.NORMAL)
        self.link_text.delete(1.0, tk.END)

        for notice in selected_notices:
            zip_file_key = f'all_template/{client}/{notice}.zip'

            try:
                # Generate a pre-signed URL
                presigned_url = self.s3_client.generate_presigned_url(
                    'get_object',
                    Params={'Bucket': self.s3_bucket_name, 'Key': zip_file_key},
                    ExpiresIn=3600
                )

                # Append the link
                self.link_text.insert(tk.END, f"{notice}.zip: {presigned_url}\n")

                # Auto-open the link in browser
                webbrowser.open(presigned_url)

                # Save Audit Log
                self.save_audit_log(client, notice, presigned_url)

            except Exception as e:
                if 'AccessDenied' in str(e):
                    messagebox.showerror("Access Denied", f"You do not have permission to download {notice}.zip")
                else:
                    messagebox.showerror("Error", f"Failed to download {notice}.zip: {str(e)}")

        self.link_text.config(state=tk.DISABLED)

    def save_audit_log(self, client, notice, link):
        with open('download_audit_log.txt', 'a') as f:
            timestamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            f.write(f"[{timestamp}] Client: {client}, Notice: {notice}, Link: {link}\n")

    def create_button(self, frame, text, color, command):
        btn = tk.Button(frame, text=text, background=color, foreground='BLACK', 
                        width=20, height=2, border=1, cursor='hand2',
                        font=('Arial', 12, 'bold'), command=command)
        btn.pack(pady=5)
        return btn

    def create_labeled_button(self, frame, label_text, button_text, color, command):
        container = tk.Frame(frame, bg='#020f12')
        container.pack(pady=5, fill=tk.X)

        label = tk.Label(container, text=label_text, height=3, border=1, width=20, bg='#020f12', fg='white')
        label.grid(row=0, column=0, padx=10)
        btn = tk.Button(container, text=button_text, background=color, foreground='BLACK',
                        width=20, height=2, border=1, cursor='hand2',
                        font=('Arial', 12, 'bold'), command=command)
        btn.grid(row=0, column=1, padx=10)
        return btn

    def select_data_file(self):
        self.data_file = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx")])
        if self.data_file:
            logging.info(f"Selected data file: {self.data_file}")
            self.status_var.set(f"Status: Data file selected")

    def select_template_dir(self):
        self.template_dir = filedialog.askdirectory()
        if self.template_dir:
            logging.info(f"Selected templates directory: {self.template_dir}")
            self.template_manager = TemplateManager(self.template_dir)  # Initialize TemplateManager
            self.status_var.set(f"Status: Templates directory selected")

    def select_images_dir(self):
        """Open directory dialog to select the images directory."""
        self.images_dir = filedialog.askdirectory()
        if self.images_dir:
            log_message = f"Selected images directory: {self.images_dir}"
            logging.info(log_message)
            self.status_var.set(f"Status: Images directory selected")

            # copying images after selecting the image dir
            self.copy_images()

    def copy_images(self):
        # Ensure the OUTPUT directory exists before copying
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

        images = os.listdir(self.images_dir)
        
        for image in images:
            src_image_path = os.path.join(self.images_dir, image)
            dest_image_path = os.path.join(self.output_dir, image)
            
            if os.path.isfile(src_image_path) and image.lower().endswith(('.png', '.jpg', '.jpeg')):
                try:
                    shutil.copy(src_image_path, dest_image_path)
                    logging.info(f"Copied image {image} to the output directory.")
                except Exception as e:
                    logging.error(f"Failed to copy image {image}: {e}")
            else:
                logging.warning(f"Skipping non-image file: {src_image_path}")
    
    def exit(self):
        self.root.quit()  # Stop the GUI

        if ray.is_initialized():  # Check if Ray is running
            ray.shutdown()  # Shutdown Ray properly
    
    def show_message(self, title, message):
        messagebox.showinfo(title, message)
        self.status_var.set(f"Status: {message}")

    def configure_logging(self):        
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.DEBUG)

        try:
            formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            text_handler = TextHandler(self.log_text)
            text_handler.setLevel(logging.INFO)
            text_handler.setFormatter(formatter)
            root_logger.addHandler(text_handler)

            for handler in root_logger.handlers[:]:
                if isinstance(handler, logging.StreamHandler):
                    root_logger.removeHandler(handler)

        except Exception as e:
            self.log_text.configure(state='normal')
            self.log_text.insert(tk.END, f"Logging setup failed: {e}\n")
            self.log_text.configure(state='disabled')

    def configure_logging_file(self, info_log_file, error_log_file):
        # Create separate handlers for INFO and ERROR messages
        info_handler = logging.FileHandler(info_log_file, encoding='utf-8')
        error_handler = logging.FileHandler(error_log_file, encoding='utf-8')

        # Set the logging level for each handler
        info_handler.setLevel(logging.INFO)
        error_handler.setLevel(logging.ERROR)

        # Create formatters for each handler
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        info_handler.setFormatter(formatter)
        error_handler.setFormatter(formatter)

        # Add the handlers to the root logger
        root_logger = logging.getLogger()
        root_logger.addHandler(info_handler)
        root_logger.addHandler(error_handler)

    def process_files(self):
        if not self.data_file or not self.template_dir:
            self.show_message("Warning", "Please select both data file and templates directory.")
            return

        self.is_stopped.clear()  # Reset the stop flag
        self.is_paused.clear()   # Start in a running state

        self.merge_btn.config(state='disabled')
        self.pdf_compress_btn.config(state='disabled')
        self.upload_btn.config(state='disabled')
        self.data_file_btn.config(state='disabled')
        self.template_dir_btn.config(state='disabled')
        self.image_dir_btn.config(state='disabled')
        self.pdf_batch_size_input.config(state='disabled')
        self.merge_batch_size_input.config(state='disabled')

        # Run the event loop in the main thread
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(self.async_process_files())
        else:
            threading.Thread(target=self.run_async_loop, daemon=True).start()

    def run_async_loop(self):
        """Run the asyncio event loop."""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self.async_process_files())
        except Exception as e:
            logging.error(f"Error during file processing: {e}")
        finally:
            loop.close()

    async def async_process_files(self):
        """Asynchronous file processing with pause and stop support."""
        try:
            pdf_batch_size = int(self.pdf_batch_size_var.get())
            data_list = self.template_manager.load_data(self.data_file)
            templates = self.template_manager.load_templates()
            logging.info("Processing files...")

            self.pdf_processor = PDFFileProcessor(self.template_dir, self.is_disabled, self.is_enabled, self.is_paused, 
                                                  self.is_stopped, update_status_callback=self.update_status_var)

            # Process files in batches asynchronously
            await self.pdf_processor.process_files_in_batches(data_list, self.output_dir, templates, pdf_batch_size)

            self.show_message("Success", "Files processed successfully.")
            self.enable_buttons()
            self.merge_btn.config(state='normal')  # Enable Merge PDFs button after processing
        except Exception as e:
            logging.error(f"Error during file processing: {e}")
            self.show_message("Error", f"An error occurred: {e}")
            self.enable_buttons()

    def merge_pdfs(self):
        if not self.data_file or not self.template_dir:
            self.show_message("Warning", "Please select both data file and templates directory.")
            return

        self.is_stopped.clear()  # Reset the stop flag
        self.is_paused.clear()   # Start in a running state

        self.pdf_process_btn.config(state='disabled')
        self.pdf_compress_btn.config(state='disabled')
        self.upload_btn.config(state='disabled')
        self.data_file_btn.config(state='disabled')
        self.template_dir_btn.config(state='disabled')
        self.image_dir_btn.config(state='disabled')
        self.pdf_batch_size_input.config(state='disabled')
        self.merge_batch_size_input.config(state='disabled')

        # Run the event loop in the main thread
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(self.async_merge_pdfs())
        else:
            threading.Thread(target=self.run_merge_processing, daemon=True).start()

    async def async_merge_pdfs(self):
        """Asynchronously merges PDFs in batches with stop and pause checks."""
        try:
            self.template_manager = TemplateManager(self.template_dir)
            merge_batch_size = int(self.merge_batch_size_var.get())
            pdf_batch_size = int(self.pdf_batch_size_var.get())
            templates = self.template_manager.load_templates()
            data_list = self.template_manager.load_data(self.data_file)

            logging.info("Merging PDFs...")
            self.merge_processor = PDFMergeProcessor(self.template_dir, self.is_paused, self.is_stopped, update_status_callback=self.update_status_var)

            await self.merge_processor.process_merge_files_in_batches(data_list, self.output_dir, templates, pdf_batch_size, merge_batch_size)

            self.show_message("Success", "PDFs merged successfully.")
        except Exception as e:
            logging.error(f"Error during PDF merging: {e}")
            self.show_message("Error", f"An error occurred: {e}")

    def compress_pdfs(self):
        """Trigger PDF compression process asynchronously."""
        
        # Check if the OUTPUT directory exists
        if not os.path.exists(self.output_dir):
            logging.error("Output directory does not exist.")
            self.status_var.set("Status: Output directory not found.")
            return

        # Check if the batch file exists
        bat_file_path = os.path.join(os.getcwd(), "compress.bat")
        if not os.path.exists(bat_file_path):
            logging.error("Compression batch file (compress.bat) not found.")
            self.root.after(0, lambda: self.show_message("Error", "Compression script (compress.bat) is missing!"))
            return

        # Update GUI status
        self.status_var.set("Status: Compressing PDFs...")
        logging.info("Starting PDF compression...")

        # Disable buttons during compression
        self.pdf_process_btn.config(state='disabled')
        self.merge_btn.config(state='disabled')
        self.upload_btn.config(state='disabled')
        self.data_file_btn.config(state='disabled')
        self.template_dir_btn.config(state='disabled')
        self.image_dir_btn.config(state='disabled')
        self.pdf_batch_size_input.config(state='disabled')
        self.merge_batch_size_input.config(state='disabled')

        # Reset stop and pause flags
        self.is_stopped.clear()
        self.is_paused.clear()

        # Run the event loop in the main thread (same as merge_pdfs)
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(self.async_compress_pdfs())
        else:
            threading.Thread(target=self.run_compression_processing, daemon=True).start()

    async def async_compress_pdfs(self):
        """Asynchronous compression process ensuring GUI updates."""
        try:
            logging.info("Starting async compression...")

            self.status_var.set("Status: Compressing PDFs...")
            self.root.update_idletasks()  # Immediate GUI update

            # Pass correct working directory
            self.pdf_compressor = PDFCompressor(
                is_paused=self.is_paused,
                is_stopped=self.is_stopped,
                update_status_callback=self.update_status_var
            )

            logging.info("Running PDF compressor...")
            await self.pdf_compressor.process_compression()

            logging.info("Compression process finished.")

            self.root.after(0, lambda: self.show_message("Success", "PDFs compressed successfully."))
            self.status_var.set("Status: Compression completed successfully!")
            self.root.update_idletasks()

        except Exception as e:
            logging.error(f"Error during PDF compression: {e}")
            self.root.after(0, lambda: self.show_message("Error", f"An error occurred: {e}"))

        finally:
            logging.info("Re-enabling buttons...")
            self.enable_buttons()



    def run_compression_processing(self):
        """Runs the compression processing asynchronously in a thread."""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self.async_compress_pdfs())
            loop.close()
        except Exception as e:
            logging.error(f"Error during compression: {e}")
            self.root.after(0, lambda: self.show_message("Error", f"An error occurred: {e}"))


    def run_merge_processing(self):
        """Runs the merge processing asynchronously."""
        try:
            asyncio.run(self.async_merge_pdfs())
            self.current_operation = None
            self.enable_buttons()
        except Exception as e:
            logging.error(f"Error during PDF merging: {e}")
            self.show_message("Error", f"An error occurred: {e}") 


    def is_connected(self):
        """Check if the machine is connected to the internet by trying to connect to a known host."""
        try:
            # Try to connect to Google DNS (or any reliable external service)
            socket.create_connection(("8.8.8.8", 53))
            return True
        except OSError:
            return False

    def prompt_s3_folder(self):
        if self.is_connected():
            self.s3_folder_url = simpledialog.askstring("S3 Folder URL", "Enter the S3 folder path (e.g., 'folder/subfolder'):")
            if self.s3_folder_url:
                logging.info(f"Selected S3 folder path: {self.s3_folder_url}")
                self.upload_to_s3()
            else:
                self.show_message("Warning", "S3 folder path is required.")
        else:
            messagebox.showwarning("Offline", "You are currently offline. Please check your internet connection and try again.")

    def upload_to_s3(self):
        if not self.s3_folder_url:
            self.show_message("Warning", "S3 folder path is not set.")
            return

        # Disable buttons during upload
        self.pdf_process_btn.config(state='disabled')
        self.pdf_compress_btn.config(state='normal')
        self.merge_btn.config(state='disabled')
        self.data_file_btn.config(state='disabled')
        self.template_dir_btn.config(state='disabled')
        self.image_dir_btn.config(state='disabled')
        self.pdf_batch_size_input.config(state='disabled')
        self.merge_batch_size_input.config(state='disabled')

        try:
            logging.info("Starting S3 upload...")
            # Use a new thread to avoid blocking the main thread
            threading.Thread(target=self.run_s3_upload, daemon=True).start()
        except Exception as e:
            logging.error(f"Error during S3 upload: {e}")
            self.show_message("Error", f"An error occurred: {e}")

    def run_s3_upload(self):
        """Run the S3 upload in a separate thread."""
        try:
            uploading_to_s3(self.output_dir, self.s3_folder_url, S3_BUCKET_NAME,
                            AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
                            AWS_REGION, self.failed_files_dir)
            self.show_message("Success", "Files uploaded to S3 successfully.")
        except Exception as e:
            logging.error(f"Error during S3 upload: {e}")
            self.show_message("Error", f"An error occurred: {e}")
        finally:
            self.enable_buttons()  # Re-enable buttons after upload

    def unprotected_pdf_processing(self):
        """Disable processing (Switch to DISABLE mode)."""
        self.is_disabled = True
        self.is_enabled = False
        self.enable_disable_btn.config(text="ENABLE", background='#50C878')

    def protected_pdf_processing(self):
        """Enable processing (Switch to ENABLE mode)."""
        self.is_disabled = False
        self.is_enabled = True
        self.enable_disable_btn.config(text="DISABLE", background="#FF5733")

    def toggle_protected_unprotected_pdf(self):
        """Toggle between ENABLE and DISABLE with confirmation."""
        if self.is_disabled:  # If currently disabled, ask to enable
            confirm = messagebox.askyesno("Confirm", "Do you want to enable password protected PDF processing?")
            if confirm:
                self.protected_pdf_processing()
                self.merge_btn.config(state='disabled')
                self.upload_btn.config(state='disabled')
        else:  # If currently enabled, ask to disable
            confirm = messagebox.askyesno("Confirm", "Do you want to disable password protected PDF processing?")
            if confirm:
                self.unprotected_pdf_processing()
                self.merge_btn.config(state='normal')
                self.upload_btn.config(state='normal')

    def pause_processing(self):
        """Pause the batch processing."""
        self.is_paused.set()
        self.pause_resume_btn.config(text="Resume", background="#FFBF00")
        self.status_var.set("Status: Pausing after current batch")

    def resume_processing(self):
        """Resume the batch processing."""
        self.is_paused.clear()
        self.pause_resume_btn.config(text="Pause", background='#FF5733')
        self.status_var.set("Status: Resuming...")

    def toggle_pause_resume(self):
        """Toggle between pause and resume."""
        if self.is_paused.is_set():
            self.resume_processing()
        else:
            self.pause_processing()

    def stop_processing(self):
        self.is_stopped.set()
        self.status_var.set("Status: Stopping after current batch")
        self.enable_buttons()  # Re-enable the buttons after stop

    def update_status_var(self, status_message):
        """Update status variable safely from the background thread."""
        self.root.after(0, lambda: self.status_var.set(status_message))

    def enable_buttons(self):
        """Enable all buttons."""
        self.pdf_process_btn.config(state='normal')
        self.pdf_compress_btn.config(state='normal')
        self.merge_btn.config(state='normal')
        self.upload_btn.config(state='normal')
        self.data_file_btn.config(state='normal')
        self.template_dir_btn.config(state='normal')
        self.image_dir_btn.config(state='normal')
        self.pdf_batch_size_input.config(state='normal')
        self.merge_batch_size_input.config(state='normal')

if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()

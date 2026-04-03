import os
import logging
import subprocess
import asyncio
import ray

@ray.remote
def run_compression(output_dir, bat_file_path, compress_dir):
    logging.info(f"----------------------- Compressing PDFs... -------------------------------\n")
    current_dir = os.getcwd()
    
    try:
        os.chdir(output_dir)
        subprocess.run(bat_file_path, shell=True)
        logging.info(f"--------------- All PDFs compressed successfully... -----------------------\n")
        pdf_files = [file for file in os.listdir(compress_dir) if file.endswith(".pdf")]
        logging.info(f"Number of PDFs in COMPRESS directory: {len(pdf_files)}")
    except Exception as e:
        logging.error(f"Error while compressing PDFs: {e}")
    finally:
        os.chdir(current_dir)


# class PDFCompressor:
#     def __init__(self, working_dir, is_paused, is_stopped, update_status_callback=None):
#         """Initialize paths correctly to avoid incorrect directory structures."""
#         self.working_dir = working_dir
#         self.output_dir = os.path.join(self.working_dir, "OUTPUT") if "OUTPUT" not in self.working_dir else self.working_dir
#         self.compress_dir = os.path.join(self.working_dir, "COMPRESS") if "COMPRESS" not in self.working_dir else os.path.join(self.working_dir, "COMPRESS")
#         self.is_paused = is_paused
#         self.is_stopped = is_stopped
#         self.update_status_callback = update_status_callback

#         # Ensure the directories exist
#         os.makedirs(self.output_dir, exist_ok=True)
#         os.makedirs(self.compress_dir, exist_ok=True)

#         logging.info(f"Compression initialized with OUTPUT: {self.output_dir}, COMPRESS: {self.compress_dir}")



class PDFCompressor:
    def __init__(self, is_paused, is_stopped, update_status_callback=None):
        """Ensure COMPRESS directory is created inside TYPST but do not recreate OUTPUT."""
        
        # Get absolute path of the TYPST folder on the Desktop
        desktop_typst_path = os.path.join(os.path.expanduser("~"), "Desktop", "TYPST")

        # Reference OUTPUT (which is already created in app.py)
        self.output_dir = os.path.join(desktop_typst_path, "OUTPUT")
        
        # Ensure COMPRESS exists
        self.compress_dir = os.path.join(desktop_typst_path, "COMPRESS")
        os.makedirs(self.compress_dir, exist_ok=True)

        self.is_paused = is_paused
        self.is_stopped = is_stopped
        self.update_status_callback = update_status_callback

        logging.info(f"Compression initialized with OUTPUT: {self.output_dir}, COMPRESS: {self.compress_dir}")


    async def process_compression(self):
        """Compress PDFs using Ghostscript directly from Python."""
        try:
            pdf_files = [f for f in os.listdir(self.output_dir) if f.endswith(".pdf")]
            if not pdf_files:
                logging.warning("No PDFs found for compression.")
                self.update_status("Status: No PDFs found for compression.")
                return

            logging.info(f"Starting compression of {len(pdf_files)} PDFs...")
            self.update_status("Status: Compressing PDFs...")

            for pdf_file in pdf_files:
                if self.is_stopped.is_set():
                    logging.info("Compression stopped.")
                    self.update_status("Status: Compression stopped.")
                    return

                while self.is_paused.is_set():
                    logging.info("Compression paused.")
                    self.update_status("Status: Compression paused.")
                    await asyncio.sleep(1)

                input_pdf = os.path.join(self.output_dir, pdf_file)
                output_pdf = os.path.join(self.compress_dir, pdf_file)

                logging.info(f"Compressing {pdf_file}...")

                # Ghostscript command for PDF compression
                command = [
                    "gswin64c", "-sDEVICE=pdfwrite",
                    "-dCompatibilityLevel=1.4", "-dNOPAUSE", "-dQUIET", "-dBATCH",
                    f"-sOutputFile={output_pdf}", input_pdf
                ]

                process = await asyncio.create_subprocess_exec(
                    *command,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE
                )
                stdout, stderr = await process.communicate()

                if process.returncode == 0:
                    logging.info(f"Compression successful: {pdf_file}")
                else:
                    logging.error(f"Compression failed for {pdf_file}: {stderr.decode()}")

            logging.info("All PDFs compressed successfully.")
            self.update_status("Status: Compression completed.")
        
        except Exception as e:
            logging.error(f"Error during PDF compression: {e}")
            self.update_status(f"Error: {e}")


    def update_status(self, message):
        """Update the GUI status safely from the background thread."""
        if self.update_status_callback:
            self.update_status_callback(f"Status: {message}")


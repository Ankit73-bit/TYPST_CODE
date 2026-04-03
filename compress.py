import os
import logging
import subprocess

def compressing_pdf(output_dir, bat_file_path, compress_dir): 
    logging.info(f"----------------------- Compressing pdf... -------------------------------\n")

    # Save the current working directory
    current_dir = os.getcwd()

    try:
        # Change directory to the output directory where the PDFs are generated
        os.chdir(output_dir)

        subprocess.run(bat_file_path)

        logging.info(f"--------------- All PDF compressed successfully... -----------------------\n")

        pdf_files = [file for file in os.listdir(compress_dir) if file.endswith(".pdf")]
        logging.info(f"Number of PDFs in COMPRESS directory: {len(pdf_files)}")
    except Exception as e:
        logging.error(f"Error while compressing PDFs: {e}")
    finally:
        # Change back to the original directory
        os.chdir(current_dir)

base_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(base_dir)

output_dir = os.path.join(base_dir, "OUTPUT")
os.makedirs(output_dir, exist_ok=True)

bat_file_path = os.path.join(base_dir, "compress.bat") 

compress_dir = os.path.join(base_dir, "COMPRESS")
os.makedirs(compress_dir, exist_ok=True)  

compressing_pdf(output_dir, bat_file_path, compress_dir)

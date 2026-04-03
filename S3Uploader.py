import os
import shutil
import logging
import ray
import boto3
from botocore.exceptions import NoCredentialsError, ClientError


@ray.remote
def upload_to_s3(local_file_path, bucket, s3_file_name, aws_access_key_id=None, aws_secret_access_key=None, aws_region=None):
    """Upload a file to S3 and return a success flag."""
    logging.debug(f"Uploading {local_file_path} to {bucket}/{s3_file_name}")
    if not all([local_file_path, bucket, s3_file_name]):
        logging.error("One or more required parameters are None.")
        return (local_file_path, False)

    try:
        s3 = boto3.client('s3', aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key, region_name=aws_region)
        s3.upload_file(
            local_file_path,
            bucket,
            s3_file_name,
            ExtraArgs={'ContentType': 'application/pdf', 'ContentDisposition': 'inline'}
        )
        logging.info(f"Successfully uploaded {local_file_path} to {bucket}/{s3_file_name}")
        return (local_file_path, True)
    except FileNotFoundError:
        logging.error(f"File {local_file_path} not found.")
    except NoCredentialsError:
        logging.error("AWS credentials not available.")
    except ClientError as e:
        logging.error(f"Failed to upload {local_file_path}: {e}")
    return (local_file_path, False)


def upload_files_ray(file_paths, s3_uri, s3_bucket_name, aws_access_key_id, aws_secret_access_key, aws_region, failed_files_dir):
    """Upload files to S3 in parallel using Ray."""
    logging.info("Starting parallel S3 upload with Ray...")
    
    # Prepare the S3 upload tasks
    upload_tasks = []
    for local_pdf_path in file_paths:
        s3_file_name = f"{s3_uri}/{os.path.basename(local_pdf_path)}"
        upload_tasks.append(upload_to_s3.remote(local_pdf_path, s3_bucket_name, s3_file_name, aws_access_key_id, aws_secret_access_key, aws_region))
    
    # Execute tasks and gather results
    results = ray.get(upload_tasks)
    
    success_count = 0
    failed_files = []

    for local_pdf_path, success in results:
        if success:
            success_count += 1
        else:
            failed_files.append(local_pdf_path)
    
    logging.info(f"{success_count} files uploaded successfully.")
    handle_failed_uploads(failed_files, failed_files_dir)
    return success_count, failed_files


def handle_failed_uploads(failed_files, failed_files_dir):
    """Handle failed uploads by logging and copying them to a failed directory."""
    if failed_files:
        logging.warning(f"{len(failed_files)} files failed to upload. Copying to {failed_files_dir}.")
        os.makedirs(failed_files_dir, exist_ok=True)
        for failed_file in failed_files:
            try:
                shutil.copy(failed_file, os.path.join(failed_files_dir, os.path.basename(failed_file)))
                logging.info(f"Copied failed file {failed_file} to {failed_files_dir}")
            except Exception as e:
                logging.error(f"Failed to copy {failed_file}: {e}")
    else:
        logging.info("No failed files to handle.")


def uploading_to_s3(output_dir, s3_uri, s3_bucket_name, aws_access_key_id, aws_secret_access_key, aws_region, failed_files_dir):
    """Main function to upload files in parallel to S3 using Ray."""
    local_file_paths = [os.path.join(output_dir, pdf_file) for pdf_file in os.listdir(output_dir) if pdf_file.endswith('.pdf')]
    logging.info(f"Found {len(local_file_paths)} PDF files to upload.")
    
    if local_file_paths:
        upload_files_ray(local_file_paths, s3_uri, s3_bucket_name, aws_access_key_id, aws_secret_access_key, aws_region, failed_files_dir)
    else:
        logging.warning("No PDF files found to upload.")


def get_count_of_files_in_bucket(aws_access_key_id=None, aws_secret_access_key=None, aws_region=None, s3_bucket_name=None, folder_name=None):
    """Get the count of files in a specific S3 folder."""
    s3 = boto3.client('s3', aws_access_key_id=aws_access_key_id, aws_secret_access_key=aws_secret_access_key, region_name=aws_region)
    file_count = 0
    continuation_token = None

    while True:
        if continuation_token:
            response = s3.list_objects_v2(Bucket=s3_bucket_name, Prefix=folder_name, ContinuationToken=continuation_token)
        else:
            response = s3.list_objects_v2(Bucket=s3_bucket_name, Prefix=folder_name)
        
        # Count the files
        file_count += len(response.get('Contents', []))

        # Continue paginating if necessary
        if 'NextContinuationToken' in response:
            continuation_token = response['NextContinuationToken']
        else:
            break

    logging.info(f"Number of files in folder '{folder_name}': {file_count}")
    return file_count


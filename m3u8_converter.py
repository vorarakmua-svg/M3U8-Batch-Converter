# Requires: pip install tqdm colorama

import os
import subprocess
import json
import shutil
import threading
from tqdm import tqdm
from colorama import init, Fore, Style

# Initialize colorama for cross-platform colored output
init(autoreset=True)

# Configuration
INPUT_DIR = r"C:\input"
OUTPUT_DIR = r"C:\output"


def check_ffmpeg_available():
    """
    Check if ffmpeg and ffprobe are available in the system PATH.
    Returns (ffmpeg_exists, ffprobe_exists, error_msg)
    """
    try:
        subprocess.run(["ffmpeg", "-version"], 
                       capture_output=True, 
                       check=True)
        ffmpeg_available = True
    except (subprocess.CalledProcessError, FileNotFoundError):
        ffmpeg_available = False
    
    try:
        subprocess.run(["ffprobe", "-version"], 
                       capture_output=True, 
                       check=True)
        ffprobe_available = True
    except (subprocess.CalledProcessError, FileNotFoundError):
        ffprobe_available = False
    
    if not ffmpeg_available or not ffprobe_available:
        missing = []
        if not ffmpeg_available:
            missing.append("ffmpeg")
        if not ffprobe_available:
            missing.append("ffprobe")
        error_msg = f"ERROR: {' and '.join(missing)} not found in system PATH. Please install FFmpeg."
        return (ffmpeg_available, ffprobe_available, error_msg)
    
    return (True, True, None)


def get_video_duration(input_file):
    """
    Get the duration of a video file using ffprobe.
    Returns duration in seconds or None if failed.
    """
    try:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            input_file
        ]
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=True
        )
        
        data = json.loads(result.stdout)
        duration = float(data["format"]["duration"])
        return duration
    
    except (subprocess.CalledProcessError, KeyError, json.JSONDecodeError, ValueError) as e:
        return None


def run_ffmpeg_with_progress(cmd_list, pbar):
    """
    Run ffmpeg command and update progress bar based on output.
    
    Args:
        cmd_list: List of command arguments for ffmpeg
        pbar: tqdm progress bar instance
    
    Returns:
        (success: bool, stderr_output: str)
    """
    try:
        # Start ffmpeg process with output to pipe
        process = subprocess.Popen(
            cmd_list,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True
        )
        
        # Read stdout for progress updates (pipe:1 writes to stdout)
        progress_lines = []
        stderr_lines = []
        stderr_lock = threading.Lock()
        
        def read_stderr():
            """Read stderr in a separate thread"""
            try:
                for line in process.stderr:
                    with stderr_lock:
                        stderr_lines.append(line)
            except:
                pass
        
        # Start stderr reader thread
        stderr_thread = threading.Thread(target=read_stderr, daemon=True)
        stderr_thread.start()
        
        # Read stdout for progress updates
        while True:
            line = process.stdout.readline()
            if not line:
                break
            
            progress_lines.append(line)
            
            # Parse progress: look for out_time_ms=...
            if "out_time_ms=" in line:
                try:
                    # Extract the milliseconds value
                    time_str = line.split("out_time_ms=")[1].strip()
                    time_ms = float(time_str)
                    # Convert microseconds to seconds
                    time_seconds = time_ms / 1_000_000
                    # Update progress bar
                    if time_seconds <= pbar.total:
                        pbar.n = time_seconds
                        pbar.refresh()
                except (ValueError, IndexError):
                    # If parsing fails, continue
                    pass
        
        # Wait for process to complete
        process.wait()
        
        # Wait a bit for stderr thread to finish
        stderr_thread.join(timeout=1.0)
        
        stderr_output = ''.join(stderr_lines)
        
        # Ensure progress bar shows completion
        if pbar.n < pbar.total:
            pbar.n = pbar.total
            pbar.refresh()
        
        # Check return code
        if process.returncode == 0:
            return (True, stderr_output)
        else:
            return (False, stderr_output)
    
    except Exception as e:
        return (False, str(e))


def convert_m3u8_to_mp4(input_file, output_file):
    """
    Convert a single M3U8 file to MP4 using a 3-stage fallback approach.
    
    Args:
        input_file: Path to input .m3u8 file
        output_file: Path to output .mp4 file
    
    Returns:
        True if successful, False otherwise
    """
    file_name = os.path.basename(input_file)
    
    # Step 1: Get total duration for progress bar
    total_duration = get_video_duration(input_file)
    
    if total_duration is None:
        print(f"{Fore.RED}ERROR: Could not determine duration for {Fore.MAGENTA}{file_name}{Fore.RED}. Skipping.")
        return False
    
    # Create progress bar
    pbar = tqdm(
        total=total_duration,
        desc=file_name,
        unit="s",
        bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt}s [{elapsed}<{remaining}, {rate_fmt}]"
    )
    
    # Attempt 1: Fast conversion (remux)
    print(f"{Fore.CYAN}Attempting fast copy for {Fore.MAGENTA}{file_name}{Fore.CYAN}...")
    copy_cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-progress", "pipe:1",
        "-i", input_file,
        "-c", "copy",
        "-y",  # Overwrite output file
        output_file
    ]
    
    success, stderr = run_ffmpeg_with_progress(copy_cmd, pbar)
    
    if success:
        pbar.close()
        # Verify output file was created and has content
        if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            print(f"{Fore.GREEN}✓ Successfully converted {Fore.MAGENTA}{file_name}{Fore.GREEN} (Fast Copy).")
            return True
        else:
            print(f"{Fore.YELLOW}⚠ Output file is empty. Attempting GPU re-encode...")
    else:
        # Print error details (limit to first 200 chars)
        error_preview = stderr[:200].replace('\n', ' ').replace('\r', ' ')
        print(f"{Fore.YELLOW}⚠ Fast copy failed for {Fore.MAGENTA}{file_name}{Fore.YELLOW}.")
        print(f"{Fore.YELLOW}  Error: {error_preview}... Attempting GPU re-encode...")
    
    # Reset progress bar for next attempt
    pbar.n = 0
    pbar.refresh()
    
    # Attempt 2: GPU re-encode (NVIDIA NVENC)
    print(f"{Fore.CYAN}Attempting GPU re-encode for {Fore.MAGENTA}{file_name}{Fore.CYAN}...")
    gpu_cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-progress", "pipe:1",
        "-i", input_file,
        "-c:v", "h264_nvenc",
        "-preset", "fast",
        "-c:a", "aac",
        "-y",
        output_file
    ]
    
    success, stderr = run_ffmpeg_with_progress(gpu_cmd, pbar)
    
    if success:
        pbar.close()
        # Verify output file was created and has content
        if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            print(f"{Fore.GREEN}✓ Successfully converted {Fore.MAGENTA}{file_name}{Fore.GREEN} (GPU Re-encode).")
            return True
        else:
            print(f"{Fore.YELLOW}⚠ Output file is empty. Attempting CPU re-encode...")
    else:
        error_preview = stderr[:200].replace('\n', ' ').replace('\r', ' ')
        print(f"{Fore.YELLOW}⚠ GPU encoding failed for {Fore.MAGENTA}{file_name}{Fore.YELLOW}.")
        print(f"{Fore.YELLOW}  Error: {error_preview}... Attempting CPU re-encode...")
    
    # Reset progress bar for next attempt
    pbar.n = 0
    pbar.refresh()
    
    # Attempt 3: CPU re-encode (libx264)
    print(f"{Fore.CYAN}Attempting CPU re-encode for {Fore.MAGENTA}{file_name}{Fore.CYAN}...")
    cpu_cmd = [
        "ffmpeg",
        "-v", "quiet",
        "-progress", "pipe:1",
        "-i", input_file,
        "-c:v", "libx264",
        "-preset", "medium",
        "-c:a", "aac",
        "-y",
        output_file
    ]
    
    success, stderr = run_ffmpeg_with_progress(cpu_cmd, pbar)
    pbar.close()
    
    if success:
        # Verify output file was created and has content
        if os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            print(f"{Fore.GREEN}✓ Successfully converted {Fore.MAGENTA}{file_name}{Fore.GREEN} (CPU Re-encode).")
            return True
        else:
            error_preview = stderr[:200].replace('\n', ' ').replace('\r', ' ')
            print(f"{Fore.RED}✗ ERROR: Failed to convert {Fore.MAGENTA}{file_name}{Fore.RED} after 3 attempts.")
            print(f"{Fore.RED}  Output file is empty. Error: {error_preview}")
            return False
    else:
        error_preview = stderr[:200].replace('\n', ' ').replace('\r', ' ')
        print(f"{Fore.RED}✗ ERROR: Failed to convert {Fore.MAGENTA}{file_name}{Fore.RED} after 3 attempts.")
        print(f"{Fore.RED}  Final error: {error_preview}")
        return False


def main():
    """
    Main function to batch convert M3U8 files to MP4.
    """
    print(f"{Fore.CYAN}{'='*60}")
    print(f"{Fore.CYAN}M3U8 Batch Converter")
    print(f"{Fore.CYAN}{'='*60}")
    
    # Check if ffmpeg and ffprobe are available
    print(f"{Fore.CYAN}Checking for FFmpeg and ffprobe...")
    ffmpeg_ok, ffprobe_ok, error_msg = check_ffmpeg_available()
    
    if not ffmpeg_ok or not ffprobe_ok:
        print(f"{Fore.RED}{error_msg}")
        return
    
    print(f"{Fore.GREEN}✓ FFmpeg tools found.")
    
    # Create output directory if it doesn't exist
    if not os.path.exists(OUTPUT_DIR):
        print(f"{Fore.CYAN}Creating output directory: {OUTPUT_DIR}")
        os.makedirs(OUTPUT_DIR)
    
    # Check if input directory exists
    if not os.path.exists(INPUT_DIR):
        print(f"{Fore.RED}ERROR: Input directory does not exist: {INPUT_DIR}")
        return
    
    # Scan for .m3u8 files
    print(f"{Fore.CYAN}Scanning for .m3u8 files in {Fore.MAGENTA}{INPUT_DIR}...")
    
    m3u8_files = []
    for root, dirs, files in os.walk(INPUT_DIR):
        for file in files:
            if file.endswith('.m3u8'):
                m3u8_files.append(os.path.join(root, file))
    
    if not m3u8_files:
        print(f"{Fore.YELLOW}No .m3u8 files found in {INPUT_DIR}")
        return
    
    print(f"{Fore.GREEN}✓ Found {len(m3u8_files)} .m3u8 file(s).")
    print(f"{Fore.CYAN}{'='*60}")
    
    # Process each file
    success_count = 0
    fail_count = 0
    
    for input_file in m3u8_files:
        # Generate output file path
        relative_path = os.path.relpath(input_file, INPUT_DIR)
        base_name = os.path.splitext(relative_path)[0]
        output_file = os.path.join(OUTPUT_DIR, base_name + '.mp4')
        
        # Create output directory structure if needed
        output_dir = os.path.dirname(output_file)
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        # Convert the file
        if convert_m3u8_to_mp4(input_file, output_file):
            success_count += 1
        else:
            fail_count += 1
        
        print(f"{Fore.CYAN}{'='*60}")
    
    # Print summary
    print(f"{Fore.CYAN}Batch conversion complete.")
    print(f"{Fore.GREEN}✓ Successfully converted: {success_count}")
    if fail_count > 0:
        print(f"{Fore.RED}✗ Failed: {fail_count}")
    print(f"{Fore.CYAN}{'='*60}")


if __name__ == "__main__":
    main()


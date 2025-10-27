# M3U8 Batch Converter

A robust Python script for batch-converting M3U8 (HTTP Live Streaming) files to MP4 format with intelligent 3-stage fallback conversion and real-time progress tracking.

## Features

- **Batch Processing**: Automatically processes all `.m3u8` files in the input directory
- **3-Stage Conversion Process**: 
  1. Fast Copy (Remux) - fastest, lossless conversion
  2. GPU Re-encode (NVIDIA NVENC) - hardware-accelerated encoding
  3. CPU Re-encode (libx264) - fallback software encoding
- **Real-time Progress**: Detailed progress bars showing current time, duration, speed, and ETA
- **Colored Terminal Output**: Color-coded messages for easy status identification
- **Automatic Directory Creation**: Creates output directories as needed
- **Error Handling**: Robust error handling with clear diagnostic messages
- **Path Validation**: Checks for FFmpeg availability before processing

## Requirements

### System Requirements
- Windows, Linux, or macOS
- FFmpeg (with ffprobe) installed and accessible in PATH

### Python Requirements
- Python 3.6 or higher
- `tqdm` - Progress bars
- `colorama` - Colored terminal output

## Installation

### 1. Install FFmpeg

**Windows:**
- Download from [FFmpeg official website](https://ffmpeg.org/download.html)
- Extract and add the `bin` folder to your system PATH
- Or use chocolatey: `choco install ffmpeg`

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

### 2. Install Python Dependencies

```bash
pip install tqdm colorama
```

Or install directly from the script header:
```bash
# The script requires: pip install tqdm colorama
```

## Configuration

Edit the following paths in `m3u8_converter.py`:

```python
INPUT_DIR = r"C:\input"     # Change to your input directory
OUTPUT_DIR = r"C:\output"   # Change to your output directory
```

For cross-platform compatibility, consider:
- Windows: `r"C:\input"`, `r"C:\output"`
- Linux/macOS: `r"/path/to/input"`, `r"/path/to/output"`

## Usage

1. Place your `.m3u8` files in the input directory
2. Run the script:
   ```bash
   python m3u8_converter.py
   ```
3. The script will:
   - Check for FFmpeg availability
   - Scan for `.m3u8` files
   - Convert each file using the 3-stage process
   - Display real-time progress
   - Show a summary at the end

## How It Works

### Stage 1: Fast Copy (Remux)
- **Speed**: Fastest
- **Quality**: Lossless (no re-encoding)
- **Command**: `ffmpeg -i input.m3u8 -c copy output.mp4`
- **Use Case**: Works when the M3U8 contains compatible codecs

### Stage 2: GPU Re-encode (NVIDIA NVENC)
- **Speed**: Fast
- **Quality**: High (hardware-accelerated)
- **Command**: `ffmpeg -i input.m3u8 -c:v h264_nvenc -c:a aac output.mp4`
- **Use Case**: When fast copy fails but you have an NVIDIA GPU
- **Note**: Falls back to CPU if GPU encoding fails

### Stage 3: CPU Re-encode (libx264)
- **Speed**: Slow
- **Quality**: High (software encoding)
- **Command**: `ffmpeg -i input.m3u8 -c:v libx264 -c:a aac output.mp4`
- **Use Case**: Ultimate fallback when both fast copy and GPU fail

## Progress Indicators

The script uses color-coded output:

- **Green** ✓: Successful conversions
- **Yellow** ⚠: Warnings (falling back to next stage)
- **Red** ✗: Errors or failures
- **Cyan**: Informational messages
- **Magenta**: File names

## Output

Converted files are saved in the output directory with the same folder structure as the input, replacing `.m3u8` extension with `.mp4`.

**Example:**
```
Input:  C:\input\video\stream.m3u8
Output: C:\output\video\stream.mp4
```

## Troubleshooting

### FFmpeg Not Found
```
ERROR: ffmpeg and ffprobe not found in system PATH. Please install FFmpeg.
```
**Solution**: Install FFmpeg and ensure it's in your system PATH.

### Could Not Determine Duration
```
ERROR: Could not determine duration for filename.m3u8. Skipping.
```
**Solution**: The M3U8 file may be corrupted or invalid. Try downloading the file again.

### All Three Stages Fail
```
ERROR: Failed to convert filename.m3u8 after 3 attempts.
```
**Solution**: 
- Check if the M3U8 file is valid
- Ensure you have read permissions
- Verify there's enough disk space
- Check if the M3U8 playlist is accessible (may require network connection for streaming segments)

### GPU Encoding Not Working
If you see GPU encoding failures, this is expected if you don't have an NVIDIA GPU or NVENC support. The script will automatically fall back to CPU encoding.

## Technical Details

### Progress Parsing
The script parses FFmpeg's progress output in real-time:
```
out_time_ms=12345678 → 12.34 seconds
```
This provides accurate progress tracking for each conversion stage.

### Error Handling
- Duration detection failures: Skip problematic files
- JSON parsing errors: Graceful fallback
- File I/O errors: Logged and skipped
- Subprocess errors: Captured and displayed

## License

This project is provided as-is for educational and personal use.

## Contributing

Feel free to submit issues or pull requests to improve this tool.

## Acknowledgments

- FFmpeg project for the powerful media conversion tools
- tqdm for beautiful progress bars
- colorama for cross-platform colored output


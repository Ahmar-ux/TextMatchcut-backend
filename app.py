"""
TextMatchCut Backend - Flask Application
Handles video processing and export
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import os
import uuid
import subprocess
import json
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
CORS(app)

app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['EXPORT_FOLDER'] = 'exports'

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['EXPORT_FOLDER'], exist_ok=True)

# FFmpeg configuration
FFMPEG_PATH = os.environ.get('FFMPEG_PATH', 'ffmpeg')
FFPROBE_PATH = os.environ.get('FFPROBE_PATH', 'ffprobe')


@app.route('/')
def index():
    return jsonify({
        'name': 'TextMatchCut API',
        'version': '1.0.0',
        'status': 'running',
        'endpoints': [
            '/api/health',
            '/api/export',
            '/api/export-gif',
            '/api/add-audio',
            '/api/trim',
            '/api/apply-filter'
        ]
    })


@app.route('/api/health')
def health():
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'version': '1.0.0'
    })


@app.route('/api/export', methods=['POST'])
def export_video():
    """
    Export video from frames to MP4
    """
    try:
        fps = int(request.form.get('fps', 30))
        quality = request.form.get('quality', 'high')
        resolution = request.form.get('resolution', '1920x1080')
        frame_count = int(request.form.get('frameCount', 0))
        
        quality_settings = {
            'low': {'crf': 28, 'preset': 'fast'},
            'medium': {'crf': 23, 'preset': 'medium'},
            'high': {'crf': 18, 'preset': 'slow'}
        }
        
        settings = quality_settings.get(quality, quality_settings['high'])
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        # Save frames
        for i in range(frame_count):
            frame_key = f'frame_{i}'
            if frame_key in request.files:
                frame = request.files[frame_key]
                frame_path = os.path.join(job_dir, f'frame_{i:05d}.png')
                frame.save(frame_path)
        
        output_path = os.path.join(job_dir, 'output.mp4')
        
        cmd = [
            FFMPEG_PATH, '-y',
            '-framerate', str(fps),
            '-i', os.path.join(job_dir, 'frame_%05d.png'),
            '-s', resolution,
            '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p',
            '-crf', str(settings['crf']),
            '-preset', settings['preset'],
            '-movflags', '+faststart',
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': f'FFmpeg error: {result.stderr}'}), 500
        
        return send_file(
            output_path,
            mimetype='video/mp4',
            as_attachment=True,
            download_name=f'textmatchcut_{datetime.now().strftime("%Y%m%d_%H%M%S")}.mp4'
        )
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/export-gif', methods=['POST'])
def export_gif():
    """
    Export video as GIF
    """
    try:
        fps = int(request.form.get('fps', 15))
        width = int(request.form.get('width', 480))
        frame_count = int(request.form.get('frameCount', 0))
        
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        # Save frames
        for i in range(frame_count):
            frame_key = f'frame_{i}'
            if frame_key in request.files:
                frame = request.files[frame_key]
                frame_path = os.path.join(job_dir, f'frame_{i:05d}.png')
                frame.save(frame_path)
        
        output_path = os.path.join(job_dir, 'output.gif')
        
        cmd = [
            FFMPEG_PATH, '-y',
            '-framerate', str(fps),
            '-i', os.path.join(job_dir, 'frame_%05d.png'),
            '-vf', f'fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
            '-loop', '0',
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': f'Error: {result.stderr}'}), 500
        
        return send_file(
            output_path,
            mimetype='image/gif',
            as_attachment=True
        )
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/add-audio', methods=['POST'])
def add_audio():
    """
    Add audio track to video
    """
    try:
        if 'video' not in request.files or 'audio' not in request.files:
            return jsonify({'error': 'Video and audio required'}), 400
        
        video = request.files['video']
        audio = request.files['audio']
        
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        video_path = os.path.join(job_dir, 'video')
        audio_path = os.path.join(job_dir, 'audio')
        output_path = os.path.join(job_dir, 'output.mp4')
        
        video.save(video_path)
        audio.save(audio_path)
        
        cmd = [
            FFMPEG_PATH, '-y',
            '-i', video_path,
            '-i', audio_path,
            '-c:v', 'copy',
            '-c:a', 'aac',
            '-strict', 'experimental',
            '-shortest',
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': result.stderr}), 500
        
        return send_file(output_path, mimetype='video/mp4', as_attachment=True)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/trim', methods=['POST'])
def trim_video():
    """
    Trim video to specified duration
    """
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file'}), 400
        
        video = request.files['video']
        start = float(request.form.get('start', 0))
        end = float(request.form.get('end', 10))
        
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        video_path = os.path.join(job_dir, 'input')
        output_path = os.path.join(job_dir, 'output.mp4')
        
        video.save(video_path)
        
        cmd = [
            FFMPEG_PATH, '-y',
            '-i', video_path,
            '-ss', str(start),
            '-to', str(end),
            '-c', 'copy',
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': result.stderr}), 500
        
        return send_file(output_path, mimetype='video/mp4', as_attachment=True)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/apply-filter', methods=['POST'])
def apply_filter():
    """
    Apply video filter/effect
    """
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file'}), 400
        
        video = request.files['video']
        filter_type = request.form.get('filter', 'none')
        intensity = float(request.form.get('intensity', 1.0))
        
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        video_path = os.path.join(job_dir, 'input')
        output_path = os.path.join(job_dir, 'output.mp4')
        
        video.save(video_path)
        
        filters = {
            'grayscale': 'hue=s=0',
            'sepia': 'colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131',
            'blur': f'boxblur={int(intensity)}:1',
            'brightness': f'eq=brightness={intensity * 0.3}',
            'contrast': f'eq=contrast={1 + intensity}',
            'saturation': f'eq=saturation={1 + intensity}',
            'warm': f'eq=temperature={6500 + int(intensity) * 3000}',
            'cool': f'eq=temperature={6500 - int(intensity) * 3000}',
            'vintage': 'curves=vintage',
            'vignette': 'vignette=PI/4'
        }
        
        filter_str = filters.get(filter_type.lower(), '')
        
        if not filter_str:
            return jsonify({'error': f'Unknown filter: {filter_type}'}), 400
        
        cmd = [
            FFMPEG_PATH, '-y',
            '-i', video_path,
            '-vf', filter_str,
            '-c:a', 'copy',
            output_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': result.stderr}), 500
        
        return send_file(output_path, mimetype='video/mp4', as_attachment=True)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/video-info', methods=['POST'])
def video_info():
    """
    Get video information
    """
    try:
        if 'video' not in request.files:
            return jsonify({'error': 'No video file'}), 400
        
        video = request.files['video']
        
        job_id = str(uuid.uuid4())
        job_dir = os.path.join(app.config['EXPORT_FOLDER'], job_id)
        os.makedirs(job_dir, exist_ok=True)
        
        video_path = os.path.join(job_dir, 'video')
        video.save(video_path)
        
        cmd = [
            FFPROBE_PATH,
            '-v', 'quiet',
            '-print_format', 'json',
            '-show_format',
            '-show_streams',
            video_path
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            return jsonify({'error': 'Could not read video'}), 500
        
        info = json.loads(result.stdout)
        
        return jsonify({
            'duration': float(info.get('format', {}).get('duration', 0)),
            'size': int(info.get('format', {}).get('size', 0)),
            'format': info.get('format', {}).get('format_name', 'unknown')
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/cleanup', methods=['POST'])
def cleanup():
    """
    Clean up old export files
    """
    try:
        import time
        max_age = 3600
        
        for folder in [app.config['EXPORT_FOLDER'], app.config['UPLOAD_FOLDER']]:
            for item in os.listdir(folder):
                item_path = os.path.join(folder, item)
                if os.path.isdir(item_path):
                    mtime = os.path.getmtime(item_path)
                    if time.time() - mtime > max_age:
                        import shutil
                        shutil.rmtree(item_path)
        
        return jsonify({'status': 'cleanup complete'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({'error': 'File too large. Max 500MB'}), 413


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)

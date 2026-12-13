from flask import Blueprint, request, jsonify, Response
from services.assistant_service import process_assistant_query, transcribe_voice_wav, synthesize_speech_mp3

assistant_bp = Blueprint('assistant_bp', __name__)


@assistant_bp.route('/chat', methods=['POST'])
def chat():
    data = request.get_json() or {}
    message = (data.get('message') or data.get('query') or '').strip()
    language = (data.get('language') or data.get('lang') or 'en').lower()
    user_name = data.get('user_name', 'Patient')

    if not message:
        return jsonify({'error': 'Message cannot be empty'}), 400

    result = process_assistant_query(message, lang=language, user_name=user_name)
    return jsonify(result), 200


@assistant_bp.route('/transcribe', methods=['POST'])
def transcribe():
    audio_file = request.files.get('audio')
    language = (request.form.get('language') or request.form.get('lang') or 'en').lower()
    if not audio_file:
        return jsonify({'error': 'No audio file uploaded'}), 400

    wav_bytes = audio_file.read(6 * 1024 * 1024)
    if len(wav_bytes) > 5 * 1024 * 1024:
        return jsonify({'error': 'Audio recording too large (max 5MB)'}), 413

    result = transcribe_voice_wav(wav_bytes, lang=language)
    status = result.pop('status', 200)
    return jsonify(result), status


@assistant_bp.route('/tts', methods=['POST'])
def tts():
    data = request.get_json() or {}
    text = (data.get('text') or '').strip()
    language = (data.get('language') or data.get('lang') or 'en').lower()

    result = synthesize_speech_mp3(text, lang=language)
    if not result.get('success'):
        return jsonify({'error': result.get('error', 'TTS unavailable')}), result.get('status', 503)

    return Response(result['audio'], mimetype='audio/mpeg')

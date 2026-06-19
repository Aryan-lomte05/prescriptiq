import React, { useState, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Mic, MicOff, Type, X, ArrowRight, Loader2 } from 'lucide-react';
import { api } from '../lib/api';
import './SymptomIntake.css';

export const SymptomIntake = () => {
  const navigate = useNavigate();
  const [mode, setMode] = useState('text'); // 'voice' | 'text'
  const [textInput, setTextInput] = useState('');
  const [symptoms, setSymptoms] = useState([]);
  const [transcript, setTranscript] = useState('');
  const [recording, setRecording] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);

  const startRecording = async () => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream, { mimeType: 'audio/webm' });
      chunksRef.current = [];
      mr.ondataavailable = e => chunksRef.current.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        const reader = new FileReader();
        reader.onloadend = async () => {
          const base64 = reader.result.split(',')[1];
          setLoading(true);
          try {
            const result = await api.processSymptomVoice(base64, 'auto');
            setTranscript(result.transcript_en || result.transcript || '');
            if (result.symptoms?.length) setSymptoms(prev => [...new Set([...prev, ...result.symptoms])]);
          } catch (e) {
            setError('Voice processing failed. Try typing your symptoms instead.');
          } finally {
            setLoading(false);
          }
        };
        reader.readAsDataURL(blob);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setRecording(true);
    } catch {
      setError('Microphone access denied. Please type your symptoms.');
      setMode('text');
    }
  };

  const stopRecording = () => {
    mediaRecorderRef.current?.stop();
    setRecording(false);
  };

  const parseTextSymptoms = (text) => {
    // simple local extraction from text
    const words = text.toLowerCase().split(/[,.\n]+/).map(s => s.trim()).filter(s => s.length > 2);
    return [...new Set(words)].slice(0, 8);
  };

  const removeSymptom = (idx) => {
    setSymptoms(s => s.filter((_, i) => i !== idx));
  };

  const handleContinue = () => {
    const finalSymptoms = symptoms.length > 0
      ? symptoms
      : (textInput ? parseTextSymptoms(textInput) : []);
    navigate('/scan', { state: { symptoms: finalSymptoms, symptomText: textInput || transcript } });
  };

  return (
    <div className="intake-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Symptoms</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="intake-content">
        <div className="intake-hero fade-in-up">
          <h1 className="font-display">What brought you to the doctor today?</h1>
          <p>Tell us in your own words — voice or text.</p>
        </div>

        {/* Mode Toggle */}
        <div className="mode-toggle fade-in-up fade-in-up-delay-1">
          <button className={`mode-btn${mode === 'voice' ? ' active' : ''}`} onClick={() => setMode('voice')}>
            <Mic size={16} /> Voice
          </button>
          <button className={`mode-btn${mode === 'text' ? ' active' : ''}`} onClick={() => setMode('text')}>
            <Type size={16} /> Text
          </button>
        </div>

        {/* Voice Mode */}
        {mode === 'voice' && (
          <div className="voice-area fade-in-up">
            <button
              className={`mic-button${recording ? ' recording' : ''}`}
              onClick={recording ? stopRecording : startRecording}
              aria-label={recording ? 'Stop recording' : 'Start recording'}
            >
              {loading
                ? <Loader2 size={36} color="var(--color-primary)" style={{ animation: 'spin 1s linear infinite' }} />
                : recording
                  ? <MicOff size={36} color="#fff" />
                  : <Mic size={36} color="var(--color-primary)" />
              }
            </button>
            <p className={`mic-status${recording ? ' active' : ''}`}>
              {recording ? '🔴 Listening... tap to stop' : loading ? 'Processing voice…' : 'Tap to start speaking'}
            </p>
            {transcript && (
              <div className="transcript-box">{transcript}</div>
            )}
          </div>
        )}

        {/* Text Mode */}
        {mode === 'text' && (
          <div className="text-area-group fade-in-up">
            <label className="text-area-label">Describe your symptoms</label>
            <textarea
              className="symptom-textarea"
              placeholder="e.g. Fever, body ache, sore throat since 2 days…"
              value={textInput}
              onChange={e => setTextInput(e.target.value)}
            />
          </div>
        )}

        {/* Error */}
        {error && (
          <div style={{ background: 'var(--color-alert-light)', border: '1px solid var(--color-alert)', borderRadius: 12, padding: '12px 16px', color: 'var(--color-alert)', fontSize: '0.875rem' }}>
            {error}
          </div>
        )}

        {/* Extracted Symptom Chips */}
        {symptoms.length > 0 && (
          <div>
            <p className="text-area-label" style={{ marginBottom: 8 }}>Extracted symptoms</p>
            <div className="chip-area">
              {symptoms.map((s, i) => (
                <span key={i} className="chip">
                  {s}
                  <button className="chip-remove" onClick={() => removeSymptom(i)} aria-label={`Remove ${s}`}>
                    <X size={10} strokeWidth={3} />
                  </button>
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="intake-footer">
        <button
          className="btn btn-primary btn-full"
          onClick={handleContinue}
          style={{ fontSize: '1rem', padding: '16px' }}
        >
          Continue to Scan <ArrowRight size={18} />
        </button>
      </div>
    </div>
  );
};

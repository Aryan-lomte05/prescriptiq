import React, { useState, useRef, useCallback, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Mic, MicOff, Type, X, ArrowRight, Loader2 } from 'lucide-react';
import gsap from 'gsap';
import { api } from '../lib/api';
import { useTranslation } from '../lib/i18n';
import './SymptomIntake.css';

export const SymptomIntake = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [mode, setMode] = useState('text'); // 'voice' | 'text'
  const [textInput, setTextInput] = useState('');
  const [symptoms, setSymptoms] = useState([]);
  const [transcript, setTranscript] = useState('');
  const [recording, setRecording] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showNotice, setShowNotice] = useState(false);
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);

  const micButtonRef = useRef(null);
  const micPulseRef = useRef(null);

  // GSAP Voice breathing recording animation
  useEffect(() => {
    let pulseAnim;
    let buttonAnim;
    if (recording && micPulseRef.current && micButtonRef.current) {
      pulseAnim = gsap.fromTo(micPulseRef.current,
        { scale: 1, opacity: 0.8 },
        { scale: 1.6, opacity: 0, duration: 1.5, repeat: -1, ease: 'power2.out' }
      );
      buttonAnim = gsap.fromTo(micButtonRef.current,
        { scale: 1 },
        { scale: 1.05, duration: 0.75, repeat: -1, yoyo: true, ease: 'sine.inOut' }
      );
    }
    return () => {
      if (pulseAnim) pulseAnim.kill();
      if (buttonAnim) buttonAnim.kill();
    };
  }, [recording]);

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
            setError(t('intake.voiceError'));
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
      setError(t('intake.micDeniedError'));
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

  const handleContinue = async () => {
    if (mode === 'text' && textInput.trim() && symptoms.length === 0) {
      setLoading(true);
      setError('');
      setShowNotice(false);
      try {
        const response = await api.extractSymptomsFromText(textInput);
        const extracted = response.symptoms || [];
        setSymptoms(extracted);
        setLoading(false);
        navigate('/scan', { state: { symptoms: extracted, symptomText: textInput } });
      } catch (err) {
        console.error("LLM extraction failed, falling back to basic parsing:", err);
        const fallback = parseTextSymptoms(textInput);
        setSymptoms(fallback);
        setShowNotice(true);
        setLoading(false);
        return;
      }
    } else {
      const finalSymptoms = symptoms.length > 0
        ? symptoms
        : (textInput ? parseTextSymptoms(textInput) : []);
      navigate('/scan', { state: { symptoms: finalSymptoms, symptomText: textInput || transcript } });
    }
  };

  return (
    <div className="intake-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>{t('intake.pageTitle')}</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="intake-content">
        <div className="intake-hero fade-in-up">
          <h1 className="font-display">{t('intake.heroHeading')}</h1>
          <p>{t('intake.heroSubtext')}</p>
        </div>

        {/* Mode Toggle */}
        <div className="mode-toggle fade-in-up fade-in-up-delay-1">
          <button className={`mode-btn${mode === 'voice' ? ' active' : ''}`} onClick={() => setMode('voice')}>
            <Mic size={16} /> {t('intake.modeVoice')}
          </button>
          <button className={`mode-btn${mode === 'text' ? ' active' : ''}`} onClick={() => setMode('text')}>
            <Type size={16} /> {t('intake.modeText')}
          </button>
        </div>

        {/* Voice Mode */}
        {mode === 'voice' && (
          <div className="voice-area fade-in-up" style={{ position: 'relative', overflow: 'hidden' }}>
            <div style={{ position: 'relative', width: 92, height: 92, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              {recording && <div ref={micPulseRef} className="mic-pulse-ring" />}
              <button
                ref={micButtonRef}
                className={`mic-recording-button ${recording ? 'is-recording' : ''}`}
                onClick={recording ? stopRecording : startRecording}
                aria-label={recording ? t('intake.stopRecording') : t('intake.startRecording')}
              >
                {loading
                  ? <Loader2 size={32} className="spinner" />
                  : recording
                    ? <MicOff size={32} />
                    : <Mic size={32} />
                }
              </button>
            </div>
            <p className={`mic-status${recording ? ' active' : ''}`} style={{ fontWeight: 600, color: recording ? 'var(--color-alert)' : 'var(--color-primary)' }}>
              {recording ? t('intake.listening') : loading ? t('intake.processingVoice') : t('intake.tapToSpeak')}
            </p>
            {transcript && (
              <div className="transcript-box">{transcript}</div>
            )}
          </div>
        )}

        {/* Text Mode */}
        {mode === 'text' && (
          <div className="text-area-group fade-in-up">
            <label className="text-area-label">{t('intake.textareaLabel')}</label>
            <textarea
              className="symptom-textarea"
              placeholder={t('intake.textareaPlaceholder')}
              value={textInput}
              onChange={e => setTextInput(e.target.value)}
            />
            {showNotice && (
              <p className="notice-text" style={{ color: 'var(--color-amber)', fontSize: '0.825rem', marginTop: 8, fontWeight: 600 }}>
                Using basic parsing — check your connection
              </p>
            )}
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
            <p className="text-area-label" style={{ marginBottom: 8 }}>{t('intake.extractedSymptoms')}</p>
            <div className="chip-area">
              {symptoms.map((s, i) => (
                <span key={i} className="chip">
                  {s}
                  <button className="chip-remove" onClick={() => removeSymptom(i)} aria-label={t('intake.removeSymptom', { symptom: s })}>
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
          style={{ fontSize: '1rem', padding: '16px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 }}
          disabled={loading}
        >
          {loading ? (
            <Loader2 className="spinner" size={18} />
          ) : (
            <>
              {t('intake.continueBtn')} <ArrowRight size={18} />
            </>
          )}
        </button>
      </div>
    </div>
  );
};

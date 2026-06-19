import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, Camera, Upload, Mic, Loader2, ListPlus, ShieldAlert, AlertTriangle } from 'lucide-react';
import gsap from 'gsap';
import { api } from '../lib/api';
import { useTranslation } from '../lib/i18n';
import './PrescriptionScan.css';


export const PrescriptionScan = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const symptoms = location.state?.symptoms || [];
  const { t } = useTranslation();

  const [tab, setTab] = useState('camera'); // 'camera' | 'upload' | 'voice' | 'manual'
  const [loading, setLoading] = useState(false);
  const [cameraPermissionError, setCameraPermissionError] = useState(false);
  const [ocrError, setOcrError] = useState(false);
  
  // Camera state
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [cameraActive, setCameraActive] = useState(false);

  // Upload state
  const [previewImage, setPreviewImage] = useState(null);
  const fileInputRef = useRef(null);

  // Voice state
  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const [recording, setRecording] = useState(false);
  const [voiceTranscript, setVoiceTranscript] = useState('');
  const [extractedSymptoms, setExtractedSymptoms] = useState([]);

  // Manual state
  const [manualMeds, setManualMeds] = useState([{ name: '', strength: '', frequency: '', duration: '' }]);
  const [activeSuggestionRow, setActiveSuggestionRow] = useState(null);
  const [filteredSuggestions, setFilteredSuggestions] = useState([]);
  const debounceTimer = useRef(null);

  useEffect(() => {
    return () => {
      if (debounceTimer.current) clearTimeout(debounceTimer.current);
    };
  }, []);

  // GSAP animation refs
  const scannerBeamRef = useRef(null);
  const micPulseRef = useRef(null);
  const micButtonRef = useRef(null);
  const symptomChipsContainerRef = useRef(null);

  // --- Camera Logic ---
  const startCamera = async () => {
    setCameraPermissionError(false);
    setOcrError(false);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        streamRef.current = stream;
        setCameraActive(true);
      }
    } catch (e) {
      setCameraPermissionError(true);
    }
  };

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => t.stop());
      streamRef.current = null;
      setCameraActive(false);
    }
  };

  const captureImage = () => {
    if (!videoRef.current) return;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth;
    canvas.height = videoRef.current.videoHeight;
    canvas.getContext('2d').drawImage(videoRef.current, 0, 0);
    const base64 = canvas.toDataURL('image/jpeg').split(',')[1];
    processImage(base64);
  };

  // --- Upload Logic ---
  const handleFileUpload = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setPreviewImage(reader.result);
      const base64 = reader.result.split(',')[1];
      processImage(base64);
    };
    reader.readAsDataURL(file);
  };

  // --- Voice Logic ---
  const toggleRecording = async () => {
    if (recording) {
      mediaRecorderRef.current?.stop();
      setRecording(false);
      return;
    }
    setOcrError(false);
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
          processVoice(base64);
        };
        reader.readAsDataURL(blob);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setRecording(true);
    } catch {
      setOcrError(true); // Treat as general voice intake error
    }
  };

  // --- API Handlers ---
  const processImage = async (base64) => {
    setLoading(true);
    setOcrError(false);
    stopCamera();
    try {
      // Try dual-model OCR first (Groq + Qwen consensus → better accuracy)
      // Falls back to single-model if dual endpoint fails (e.g. key not configured)
      let result;
      try {
        result = await api.processPrescriptionDualOcr(base64, 'auto');
        // DualOCRResponse.medicines are ConsensedMedicine — add _source flag for CorrectionScreen
        result = { ...result, medicines: result.medicines.map(m => ({ ...m, _dual: true })) };
      } catch {
        // Fallback: single model
        result = await api.processPrescriptionOcr(base64, 'auto');
      }
      // Image data is discarded immediately after API resolution
      navigate('/correction', { state: { rawMedicines: result.medicines, symptoms } });
    } catch (e) {
      setOcrError(true);
      setLoading(false);
    }
  };

  const processVoice = async (base64) => {
    setLoading(true);
    setOcrError(false);
    try {
      const result = await api.processPrescriptionVoice(base64, 'auto');
      navigate('/correction', { state: { rawMedicines: result.medicines, symptoms } });
    } catch (e) {
      setOcrError(true);
      setLoading(false);
    }
  };

  const submitManual = () => {
    const valid = manualMeds.filter(m => m.name.trim() !== '');
    if (valid.length === 0) {
      setOcrError(true);
      return;
    }
    navigate('/correction', { state: { rawMedicines: valid, symptoms } });
  };

  useEffect(() => {
    if (tab === 'camera') startCamera();
    else stopCamera();
    return stopCamera;
  }, [tab]);

  // GSAP Scanner Beam Animation
  useEffect(() => {
    let anim;
    if (loading && scannerBeamRef.current) {
      anim = gsap.fromTo(scannerBeamRef.current,
        { top: '5%' },
        { top: '95%', duration: 1.5, repeat: -1, yoyo: true, ease: 'sine.inOut' }
      );
    }
    return () => { if (anim) anim.kill(); };
  }, [loading, tab]);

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

  return (
    <div className="scan-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)} aria-label={t('common.goBack')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>{t('scan.pageTitle')}</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="scan-tabs">
        <button className={`scan-tab ${tab === 'camera' ? 'active' : ''}`} onClick={() => setTab('camera')}><Camera size={16}/> {t('scan.tabCamera')}</button>
        <button className={`scan-tab ${tab === 'upload' ? 'active' : ''}`} onClick={() => setTab('upload')}><Upload size={16}/> {t('scan.tabUpload')}</button>
        <button className={`scan-tab ${tab === 'voice' ? 'active' : ''}`} onClick={() => setTab('voice')}><Mic size={16}/> {t('scan.tabVoice')}</button>
        <button className={`scan-tab ${tab === 'manual' ? 'active' : ''}`} onClick={() => setTab('manual')}><ListPlus size={16}/> {t('scan.tabManual')}</button>
      </div>

      <div className="scan-content">
        {/* DESIGNED MINIMUM STATE: OCR failure or general timeout error */}
        {ocrError && (
          <div className="scan-error-alert fade-in-up" style={{ display: 'flex', gap: 12, padding: 16, background: 'var(--color-alert-light)', borderRadius: 16, border: '1px solid var(--color-alert)' }}>
            <AlertTriangle size={20} color="var(--color-alert)" style={{ flexShrink: 0 }} />
            <div>
              <h4 style={{ fontWeight: 700, fontSize: '0.9rem', color: 'var(--color-alert)', marginBottom: 4 }}>{t('scan.ocrErrorTitle')}</h4>
              <p style={{ fontSize: '0.8rem', color: 'var(--color-text-main)', margin: 0, lineHeight: 1.4 }}>
                {t('scan.ocrErrorBody')}
              </p>
              <div style={{ display: 'flex', gap: 12, marginTop: 10 }}>
                <button className="btn btn-sm btn-ghost" style={{ padding: '4px 8px', fontSize: '0.75rem', minHeight: 28 }} onClick={() => { setOcrError(false); if (tab === 'camera') startCamera(); }}>
                  {t('scan.retry')}
                </button>
                <button className="btn btn-sm btn-destructive" style={{ padding: '4px 8px', fontSize: '0.75rem', minHeight: 28, background: 'var(--color-primary-light)', color: 'var(--color-primary)' }} onClick={() => setTab('manual')}>
                  {t('scan.typeManually')}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Camera Tab */}
        {tab === 'camera' && (
          <div className="fade-in-up" style={{ width: '100%' }}>
            {cameraPermissionError ? (
              /* DESIGNED MINIMUM STATE: Camera Permission Denied */
              <div className="camera-denied-state" style={{ textAlign: 'center', background: 'var(--color-surface)', padding: '36px 20px', borderRadius: 'var(--radius-card)', border: '1px solid var(--color-border)', display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                <ShieldAlert size={48} color="var(--color-amber)" style={{ marginBottom: 16 }} />
                <h3 style={{ fontSize: '1.2rem', fontWeight: 700, marginBottom: 8 }}>{t('scan.cameraBlockedTitle')}</h3>
                <p style={{ fontSize: '0.85rem', color: 'var(--color-text-muted)', lineHeight: 1.5, marginBottom: 20, maxWidth: 280 }}>
                  {t('scan.cameraBlockedBody')}
                </p>
                <div style={{ display: 'flex', gap: 12 }}>
                  <button className="btn btn-secondary btn-sm" onClick={() => setTab('upload')}>{t('scan.uploadImage')}</button>
                  <button className="btn btn-ghost btn-sm" onClick={startCamera}>{t('scan.tryAgain')}</button>
                </div>
              </div>
            ) : (
              <div>
                <div className="camera-container" onClick={cameraActive ? captureImage : startCamera}>
                  <video ref={videoRef} autoPlay playsInline className="camera-feed" style={{ display: cameraActive ? 'block' : 'none' }} />
                  {cameraActive ? (
                    <div className="camera-overlay">
                      <div className="camera-guide">
                        <div className="corner-br"/>
                        <div className="corner-bl"/>
                      </div>
                      {loading && <div ref={scannerBeamRef} className="scanner-beam" />}
                    </div>
                  ) : (
                    <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', background: '#222' }}>
                      {t('scan.tapToOpenCamera')}
                    </div>
                  )}
                  {loading && (
                    <div className="camera-processing">
                      <div className="scan-pulse"><Loader2 size={32} className="spinner" /></div>
                      <p>{t('scan.readingPrescription')}</p>
                    </div>
                  )}
                </div>
                <p className="scan-hint mt-4">{t('scan.frameHint')}</p>
                <div className="camera-actions mt-2">
                  <button className="capture-btn" onClick={captureImage} disabled={!cameraActive || loading} aria-label={t('scan.captureAriaLabel')}>
                    <Camera size={28} color="#fff" />
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Upload Tab */}
        {tab === 'upload' && (
          <div className="fade-in-up" style={{ width: '100%' }}>
            <input type="file" accept="image/*" ref={fileInputRef} onChange={handleFileUpload} className="hidden-file-input" />
            <div 
              className={`upload-preview-area ${previewImage ? 'has-image' : ''}`}
              onClick={() => fileInputRef.current?.click()}
            >
              {previewImage ? (
                <img src={previewImage} alt={t('scan.uploadPreviewAlt')} className="preview-img" />
              ) : (
                <>
                  <Upload size={32} color="var(--color-text-muted)" style={{ marginBottom: 12 }} />
                  <h3 style={{ fontSize: '1.125rem', marginBottom: 4 }}>{t('scan.uploadTitle')}</h3>
                  <p style={{ fontSize: '0.875rem', color: 'var(--color-text-muted)' }}>{t('scan.uploadFormats')}</p>
                </>
              )}
            </div>
            {loading && <div style={{ textAlign: 'center', marginTop: 16, color: 'var(--color-primary)' }}><Loader2 className="spinner" size={24} style={{ display: 'inline', marginRight: 8 }} /> {t('scan.readingPrescription')}</div>}
          </div>
        )}

        {/* Voice Tab */}
        {tab === 'voice' && (
          <div className="voice-scan-area fade-in-up" style={{ position: 'relative', overflow: 'hidden' }}>
            <h3 style={{ fontSize: '1.125rem', fontWeight: 700 }}>{t('scan.voiceTitle')}</h3>
            <p style={{ textAlign: 'center', fontSize: '0.85rem', color: 'var(--color-text-muted)', maxWidth: 280 }}>
              "{t('scan.voiceExample')}"
            </p>
            
            <div style={{ position: 'relative', width: 92, height: 92, display: 'flex', alignItems: 'center', justifyContent: 'center', marginTop: 12 }}>
              {recording && <div ref={micPulseRef} className="mic-pulse-ring" />}
              <button
                ref={micButtonRef}
                className={`mic-recording-button ${recording ? 'is-recording' : ''}`}
                onClick={toggleRecording}
                aria-label={recording ? t('scan.stopRecording') : t('scan.startRecording')}
              >
                {loading ? <Loader2 size={32} className="spinner" /> : <Mic size={32} />}
              </button>
            </div>
            
            <p style={{ fontWeight: 600, fontSize: '0.85rem', color: recording ? 'var(--color-alert)' : 'var(--color-primary)', marginTop: 8 }}>
              {recording ? t('scan.voiceRecording') : t('scan.voiceTapToStart')}
            </p>
 
            {voiceTranscript && (
              <div className="voice-transcript-wrapper" style={{ width: '100%', marginTop: 16 }}>
                <p style={{ fontSize: '0.75rem', fontWeight: 700, color: 'var(--color-text-muted)', textTransform: 'uppercase', marginBottom: 6 }}>{t('scan.transcriptLabel')}</p>
                <div style={{ padding: 12, background: 'var(--color-surface-2)', border: '1px solid var(--color-border)', borderRadius: 12, fontSize: '0.875rem' }}>
                  {voiceTranscript}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Manual Tab */}
        {tab === 'manual' && (
          <div className="manual-entry fade-in-up">
            <h3 style={{ fontSize: '1.125rem', marginBottom: 4, fontWeight: 700 }}>{t('scan.manualTitle')}</h3>
            {manualMeds.map((med, i) => (
              <div key={i} className="manual-medicine-row-wrapper" style={{ position: 'relative' }}>
                <div className="manual-medicine-row">
                  <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
                    <input 
                      placeholder={t('scan.placeholderMedicineName')} 
                      value={med.name} 
                      onChange={e => {
                        const val = e.target.value;
                        const newMeds = [...manualMeds]; 
                        newMeds[i].name = val; 
                        setManualMeds(newMeds);
                        
                        if (val.trim().length > 1) {
                          setActiveSuggestionRow(i);
                          if (debounceTimer.current) clearTimeout(debounceTimer.current);
                          debounceTimer.current = setTimeout(async () => {
                            try {
                              const res = await api.searchMedicines(val);
                              setFilteredSuggestions(res.results || []);
                            } catch (err) {
                              console.error(err);
                              setFilteredSuggestions([]);
                            }
                          }, 300);
                        } else {
                          setActiveSuggestionRow(null);
                          setFilteredSuggestions([]);
                          if (debounceTimer.current) clearTimeout(debounceTimer.current);
                        }
                      }} 
                      style={{ fontWeight: 600, width: '100%' }} 
                    />
                    
                    <div style={{ display: 'flex', gap: 8 }}>
                      <input placeholder={t('scan.placeholderStrength')} value={med.strength} onChange={e => {
                        const newMeds = [...manualMeds]; newMeds[i].strength = e.target.value; setManualMeds(newMeds);
                      }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                      <input placeholder={t('scan.placeholderFreq')} value={med.frequency} onChange={e => {
                        const newMeds = [...manualMeds]; newMeds[i].frequency = e.target.value; setManualMeds(newMeds);
                      }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                      <input placeholder={t('scan.placeholderDays')} type="number" value={med.duration} onChange={e => {
                        const newMeds = [...manualMeds]; newMeds[i].duration = e.target.value; setManualMeds(newMeds);
                      }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                    </div>
                  </div>
                  <button className="remove-med-btn" onClick={() => {
                    setManualMeds(manualMeds.filter((_, idx) => idx !== i));
                    if (activeSuggestionRow === i) setActiveSuggestionRow(null);
                  }} aria-label={t('scan.removeRowAriaLabel')}>&times;</button>
                </div>

                {/* Autocomplete Suggestions Dropdown */}
                {activeSuggestionRow === i && filteredSuggestions.length > 0 && (
                  <ul className="autocomplete-dropdown">
                    {filteredSuggestions.map((suggestion, sIdx) => (
                      <li 
                        key={sIdx} 
                        className="autocomplete-item"
                        onClick={() => {
                          const newMeds = [...manualMeds];
                          newMeds[i].name = suggestion;
                          setManualMeds(newMeds);
                          setActiveSuggestionRow(null);
                        }}
                      >
                        {suggestion}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
            
            <button className="add-medicine-btn mt-2" onClick={() => setManualMeds([...manualMeds, { name: '', strength: '', frequency: '', duration: '' }])}>
              {t('scan.addAnother')}
            </button>
            <div className="scan-footer" style={{ padding: '24px 0 0' }}>
              <button className="btn btn-primary btn-full" onClick={submitManual}>
                {t('scan.analyzeBtn')}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

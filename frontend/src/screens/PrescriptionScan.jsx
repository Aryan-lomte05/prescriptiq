import React, { useState, useRef } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, Camera, Upload, Mic, Loader2, ListPlus } from 'lucide-react';
import { api } from '../lib/api';
import './PrescriptionScan.css';

export const PrescriptionScan = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const symptoms = location.state?.symptoms || [];

  const [tab, setTab] = useState('camera'); // 'camera' | 'upload' | 'voice' | 'manual'
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  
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

  // Manual state
  const [manualMeds, setManualMeds] = useState([{ name: '', strength: '', frequency: '', duration: '' }]);

  // --- Camera Logic ---
  const startCamera = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        streamRef.current = stream;
        setCameraActive(true);
      }
    } catch (e) {
      setError('Camera access denied or unavailable.');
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
          processVoice(base64);
        };
        reader.readAsDataURL(blob);
      };
      mr.start();
      mediaRecorderRef.current = mr;
      setRecording(true);
    } catch {
      setError('Microphone access denied.');
    }
  };

  // --- API Handlers ---
  const processImage = async (base64) => {
    setLoading(true);
    stopCamera();
    try {
      const result = await api.processPrescriptionOcr(base64, 'auto');
      navigate('/correction', { state: { rawMedicines: result.medicines, symptoms } });
    } catch (e) {
      setError('Failed to read prescription. Please try again or use manual entry.');
      setLoading(false);
    }
  };

  const processVoice = async (base64) => {
    setLoading(true);
    try {
      const result = await api.processPrescriptionVoice(base64, 'auto');
      navigate('/correction', { state: { rawMedicines: result.medicines, symptoms } });
    } catch (e) {
      setError('Failed to process voice. Please try again.');
      setLoading(false);
    }
  };

  const submitManual = () => {
    const valid = manualMeds.filter(m => m.name.trim() !== '');
    if (valid.length === 0) {
      setError('Please enter at least one medicine.');
      return;
    }
    navigate('/correction', { state: { rawMedicines: valid, symptoms } });
  };

  React.useEffect(() => {
    if (tab === 'camera') startCamera();
    else stopCamera();
    return stopCamera;
  }, [tab]);

  return (
    <div className="scan-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Add Prescription</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="scan-tabs">
        <button className={`scan-tab ${tab === 'camera' ? 'active' : ''}`} onClick={() => setTab('camera')}><Camera size={16}/> Camera</button>
        <button className={`scan-tab ${tab === 'upload' ? 'active' : ''}`} onClick={() => setTab('upload')}><Upload size={16}/> Upload</button>
        <button className={`scan-tab ${tab === 'voice' ? 'active' : ''}`} onClick={() => setTab('voice')}><Mic size={16}/> Voice</button>
        <button className={`scan-tab ${tab === 'manual' ? 'active' : ''}`} onClick={() => setTab('manual')}><ListPlus size={16}/> Manual</button>
      </div>

      <div className="scan-content">
        {error && (
          <div style={{ background: 'var(--color-alert-light)', padding: 12, borderRadius: 12, color: 'var(--color-alert)', fontSize: '0.875rem' }}>
            {error}
          </div>
        )}

        {/* Camera Tab */}
        {tab === 'camera' && (
          <div className="fade-in-up">
            <div className="camera-container" onClick={cameraActive ? captureImage : startCamera}>
              <video ref={videoRef} autoPlay playsInline className="camera-feed" style={{ display: cameraActive ? 'block' : 'none' }} />
              {cameraActive ? (
                <div className="camera-overlay">
                  <div className="camera-guide"><div className="corner-br"/><div className="corner-bl"/></div>
                </div>
              ) : (
                <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', background: '#222' }}>
                  Tap to open camera
                </div>
              )}
              {loading && (
                <div className="camera-processing">
                  <div className="scan-pulse"><Loader2 size={32} className="spinner" /></div>
                  <p>Analyzing prescription...</p>
                </div>
              )}
            </div>
            <p className="scan-hint mt-4">Align the prescription clearly within the frame.</p>
            <div className="camera-actions mt-4">
              <button className="capture-btn" onClick={captureImage} disabled={!cameraActive || loading}>
                <Camera size={28} color="#fff" />
              </button>
            </div>
          </div>
        )}

        {/* Upload Tab */}
        {tab === 'upload' && (
          <div className="fade-in-up">
            <input type="file" accept="image/*" ref={fileInputRef} onChange={handleFileUpload} className="hidden-file-input" />
            <div 
              className={`upload-preview-area ${previewImage ? 'has-image' : ''}`}
              onClick={() => fileInputRef.current?.click()}
            >
              {previewImage ? (
                <img src={previewImage} alt="Preview" className="preview-img" />
              ) : (
                <>
                  <Upload size={32} color="var(--color-text-muted)" style={{ marginBottom: 12 }} />
                  <h3 style={{ fontSize: '1.125rem', marginBottom: 4 }}>Select image from gallery</h3>
                  <p style={{ fontSize: '0.875rem', color: 'var(--color-text-muted)' }}>JPEG, PNG, HEIC formats supported</p>
                </>
              )}
            </div>
            {loading && <div style={{ textAlign: 'center', marginTop: 16 }}><Loader2 className="spinner" size={24} /> Processing...</div>}
          </div>
        )}

        {/* Voice Tab */}
        {tab === 'voice' && (
          <div className="voice-scan-area fade-in-up">
            <h3 style={{ textAlign: 'center', fontSize: '1.125rem' }}>Dictate Medicines</h3>
            <p style={{ textAlign: 'center', fontSize: '0.9rem', color: 'var(--color-text-muted)' }}>
              "Paracetamol 500mg twice a day for 5 days..."
            </p>
            <button
              style={{ width: 88, height: 88, borderRadius: '50%', background: recording ? 'var(--color-alert)' : 'var(--color-primary)', border: 'none', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', cursor: 'pointer', marginTop: 20 }}
              onClick={toggleRecording}
            >
              {loading ? <Loader2 size={36} className="spinner" /> : <Mic size={36} />}
            </button>
            <p style={{ fontWeight: 600, color: recording ? 'var(--color-alert)' : 'var(--color-primary)' }}>
              {recording ? 'Recording... Tap to stop' : 'Tap to start recording'}
            </p>
          </div>
        )}

        {/* Manual Tab */}
        {tab === 'manual' && (
          <div className="manual-entry fade-in-up">
            <h3 style={{ fontSize: '1.125rem', marginBottom: 8 }}>Enter Medicines</h3>
            {manualMeds.map((med, i) => (
              <div key={i} className="manual-medicine-row">
                <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <input placeholder="Medicine Name (e.g. Dolo 650)" value={med.name} onChange={e => {
                    const newMeds = [...manualMeds]; newMeds[i].name = e.target.value; setManualMeds(newMeds);
                  }} style={{ fontWeight: 600 }} />
                  <div style={{ display: 'flex', gap: 8 }}>
                    <input placeholder="Strength" value={med.strength} onChange={e => {
                      const newMeds = [...manualMeds]; newMeds[i].strength = e.target.value; setManualMeds(newMeds);
                    }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                    <input placeholder="Freq (e.g. BD)" value={med.frequency} onChange={e => {
                      const newMeds = [...manualMeds]; newMeds[i].frequency = e.target.value; setManualMeds(newMeds);
                    }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                    <input placeholder="Days" type="number" value={med.duration} onChange={e => {
                      const newMeds = [...manualMeds]; newMeds[i].duration = e.target.value; setManualMeds(newMeds);
                    }} style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }} />
                  </div>
                </div>
                <button className="remove-med-btn" onClick={() => setManualMeds(manualMeds.filter((_, idx) => idx !== i))}>&times;</button>
              </div>
            ))}
            <button className="add-medicine-btn mt-2" onClick={() => setManualMeds([...manualMeds, { name: '', strength: '', frequency: '', duration: '' }])}>
              + Add Another Medicine
            </button>
            <div className="scan-footer" style={{ padding: '24px 0 0' }}>
              <button className="btn btn-primary btn-full" onClick={submitManual}>
                Analyze Alternatives
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

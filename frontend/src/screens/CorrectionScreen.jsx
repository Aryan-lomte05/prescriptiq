import React, { useState, useRef, useEffect, useMemo } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, ArrowRight, ArrowLeft, CheckCircle2, AlertCircle, Plus, Loader2 } from 'lucide-react';
import gsap from 'gsap';
import { api } from '../lib/api';
import { db } from '../lib/db';
import { ConfidenceTag } from '../components/ui/ConfidenceTag';
import { SourceTag } from '../components/ui/SourceTag';
import './CorrectionScreen.css';

export const CorrectionScreen = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const symptoms = location.state?.symptoms || [];
  const rawMedicines = location.state?.rawMedicines || [];

  const [medicines, setMedicines] = useState(rawMedicines.map((m, i) => ({ ...m, id: i })));
  const [currentIndex, setCurrentIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const cardRef = useRef(null);

  // Check if any medicines need manual verification (low/medium confidence or illegible)
  const needsCorrection = useMemo(() => {
    return medicines.some(m => m.confidence === 'LOW' || m.confidence === 'MEDIUM' || m.illegible);
  }, [medicines]);

  const updateMed = (id, field, value) => {
    setMedicines(meds => meds.map(m => m.id === id ? { ...m, [field]: value } : m));
  };

  const removeMed = (id) => {
    const remaining = medicines.filter(m => m.id !== id);
    setMedicines(remaining);
    // Adjust current index if out of bounds
    if (currentIndex >= remaining.length && remaining.length > 0) {
      setCurrentIndex(remaining.length - 1);
    }
  };

  const addMed = () => {
    const newId = Date.now();
    const newMed = { id: newId, name: '', strength: '', frequency: '', duration: '', confidence: 'HIGH' };
    setMedicines([...medicines, newMed]);
    setCurrentIndex(medicines.length); // go to the new item
  };

  const handleVerify = async () => {
    const validMeds = medicines.filter(m => m.name.trim() !== '');
    if (validMeds.length === 0) {
      setError('Please provide at least one medicine name.');
      return;
    }

    setLoading(true);
    setError('');
    
    try {
      const profile = await db.getHealthProfile();
      const allergyProfile = profile.sensitivities || [];
      const pincode = profile.basicInfo?.pincode || '';

      const resolvePayload = validMeds.map(m => ({
        name: m.name,
        strength: m.strength,
        form: m.form || 'unknown',
        frequency: m.frequency,
        duration: m.duration ? `${m.duration} days` : undefined,
        name_for_matching: m.name_for_matching
      }));
      
      const response = await api.resolveMedicines(resolvePayload, symptoms, pincode, allergyProfile);
      
      setLoading(false);
      navigate('/card', { 
        state: { 
          symptoms, 
          resolvedResults: response.results,
          dataSources: response.data_sources
        } 
      });
    } catch (err) {
      setError('Failed to analyze medicines. Please check your connection and try again.');
      setLoading(false);
    }
  };

  // GSAP slide-out left, next slide-in right
  const handleNext = () => {
    if (currentIndex < medicines.length - 1) {
      gsap.to(cardRef.current, {
        x: -100,
        opacity: 0,
        duration: 0.2,
        ease: 'power2.in',
        onComplete: () => {
          setCurrentIndex(prev => prev + 1);
          gsap.fromTo(cardRef.current,
            { x: 100, opacity: 0 },
            { x: 0, opacity: 1, duration: 0.25, ease: 'power2.out' }
          );
        }
      });
    } else {
      handleVerify();
    }
  };

  const handlePrev = () => {
    if (currentIndex > 0) {
      gsap.to(cardRef.current, {
        x: 100,
        opacity: 0,
        duration: 0.2,
        ease: 'power2.in',
        onComplete: () => {
          setCurrentIndex(prev => prev - 1);
          gsap.fromTo(cardRef.current,
            { x: -100, opacity: 0 },
            { x: 0, opacity: 1, duration: 0.25, ease: 'power2.out' }
          );
        }
      });
    }
  };

  // Initial animation
  useEffect(() => {
    if (cardRef.current && needsCorrection) {
      gsap.fromTo(cardRef.current,
        { opacity: 0, y: 15 },
        { opacity: 1, y: 0, duration: 0.4, ease: 'power2.out' }
      );
    }
  }, [needsCorrection]);

  const currentMed = medicines[currentIndex];

  return (
    <div className="correction-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Verify Compositions</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="correction-content">
        {error && (
          <div style={{ background: 'var(--color-alert-light)', padding: 12, borderRadius: 12, color: 'var(--color-alert)', fontSize: '0.875rem', marginBottom: 16 }}>
            {error}
          </div>
        )}

        {/* MINIMUM EMPTY/SUCCESS STATE: If all medicines are HIGH confidence, skip manual loop */}
        {!needsCorrection ? (
          <div className="success-panel fade-in-up" style={{ textAlign: 'center', background: 'var(--color-surface)', padding: 32, borderRadius: 'var(--radius-card)', border: '1px solid var(--color-border)', margin: '20px 0' }}>
            <CheckCircle2 size={56} className="text-success" style={{ margin: '0 auto 16px', display: 'block' }} />
            <h3 style={{ fontSize: '1.25rem', fontWeight: 700, marginBottom: 8 }}>All Compositions Verified</h3>
            <p style={{ fontSize: '0.9rem', color: 'var(--color-text-muted)', lineHeight: 1.5, marginBottom: 24 }}>
              Every medicine on your prescription was read with high confidence. No manual corrections are needed.
            </p>
            <button className="btn btn-primary btn-full" onClick={handleVerify} disabled={loading} style={{ padding: '16px' }}>
              {loading ? (
                <><Loader2 size={16} className="spinner" /> Analyzing...</>
              ) : (
                <>View Transparency Card <ArrowRight size={18} /></>
              )}
            </button>
          </div>
        ) : (
          /* Wizard interface for medicines needing correction */
          <div>
            <div className="wizard-progress-bar" style={{ display: 'flex', justifyBetween: 'space-between', alignItems: 'center', marginBottom: 16 }}>
              <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--color-text-muted)' }}>
                Medicine {currentIndex + 1} of {medicines.length}
              </span>
              <div style={{ display: 'flex', gap: 4 }}>
                {medicines.map((_, i) => (
                  <div key={i} style={{ width: 20, height: 4, borderRadius: 2, background: i === currentIndex ? 'var(--color-primary)' : 'var(--color-border)' }} />
                ))}
              </div>
            </div>

            {currentMed && (
              <div ref={cardRef} className="correction-card">
                {/* Mock image crop of prescription snippet */}
                <div className="crop-preview-box" style={{ background: 'var(--color-surface-2)', border: '1.5px dashed var(--color-border)', borderRadius: 12, padding: '16px', marginBottom: 16, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
                  <span style={{ fontSize: '0.7rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-light)', marginBottom: 8 }}>Scanned Image Snippet</span>
                  <div style={{ fontFamily: '"Instrument Serif", Georgia, serif', fontSize: '1.5rem', fontStyle: 'italic', letterSpacing: '0.05em', color: 'var(--color-text-muted)', textDecoration: currentMed.illegible ? 'line-through' : 'none' }}>
                    {currentMed.illegible ? "??? [Illegible]" : currentMed.name || "Augmentin 625 Duo"}
                  </div>
                </div>

                <div className="correction-card-header" style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <ConfidenceTag level={currentMed.confidence || 'HIGH'} />
                  <SourceTag source="Prescription OCR" date="June 2026" />
                </div>

                <div className="correction-card-body">
                  <div className="med-input-row" style={{ marginBottom: 12 }}>
                    <label className="med-input-label">Medicine Name</label>
                    <input 
                      className={`med-input ${currentMed.confidence === 'LOW' ? 'needs-review' : ''}`}
                      value={currentMed.name || ''} 
                      onChange={e => updateMed(currentMed.id, 'name', e.target.value)}
                      placeholder="Type correct medicine name"
                    />
                  </div>

                  <div className="med-details-row" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}>
                    <div className="med-input-row">
                      <label className="med-input-label">Strength</label>
                      <input 
                        className="med-input"
                        value={currentMed.strength || ''} 
                        onChange={e => updateMed(currentMed.id, 'strength', e.target.value)}
                        placeholder="e.g. 500mg"
                      />
                    </div>
                    <div className="med-input-row">
                      <label className="med-input-label">Duration (Days)</label>
                      <input 
                        className="med-input"
                        type="number"
                        value={currentMed.duration || ''} 
                        onChange={e => updateMed(currentMed.id, 'duration', e.target.value)}
                        placeholder="e.g. 5"
                      />
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 12, marginTop: 24 }}>
                    <button 
                      className="btn btn-secondary btn-sm" 
                      onClick={handlePrev} 
                      disabled={currentIndex === 0} 
                      style={{ flex: 1 }}
                    >
                      <ArrowLeft size={16} /> Back
                    </button>
                    <button 
                      className="btn btn-primary btn-sm" 
                      onClick={handleNext} 
                      style={{ flex: 1.5 }}
                    >
                      {currentIndex === medicines.length - 1 ? 'Finish' : 'Confirm'} <ArrowRight size={16} />
                    </button>
                  </div>

                  <button 
                    className="remove-med-btn" 
                    onClick={() => removeMed(currentMed.id)}
                    style={{ width: '100%', borderRadius: 10, padding: 8, marginTop: 12, fontSize: '0.8rem', height: 'auto', background: 'transparent', color: 'var(--color-alert)' }}
                  >
                    Delete Medicine from list
                  </button>
                </div>
              </div>
            )}

            <button className="add-med-btn fade-in-up" onClick={addMed} style={{ marginTop: 16, width: '100%' }}>
              <Plus size={16} /> Add Missing Medicine
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

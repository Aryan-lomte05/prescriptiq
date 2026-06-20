import React, { useState, useRef, useEffect, useMemo } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, ArrowRight, ArrowLeft, CheckCircle2, AlertCircle, Plus, Loader2 } from 'lucide-react';
import gsap from 'gsap';
import { api } from '../lib/api';
import { db } from '../lib/db';
import { ConfidenceTag } from '../components/ui/ConfidenceTag';
import { SourceTag } from '../components/ui/SourceTag';
import { useTranslation } from '../lib/i18n';
import './CorrectionScreen.css';

export const CorrectionScreen = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const symptoms = location.state?.symptoms || [];
  const rawMedicines = location.state?.rawMedicines || [];
  const { t } = useTranslation();

  const [medicines, setMedicines] = useState(rawMedicines.map((m, i) => ({ ...m, id: i })));
  const [currentIndex, setCurrentIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [userCoords, setUserCoords] = useState(null);

  // Request GPS on mount so kendra lookup works
  useEffect(() => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => setUserCoords({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
        () => {} // silently ignore if denied
      );
    }
  }, []);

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
      setError(t('correction.noMedError'));
      return;
    }

    setLoading(true);
    setError('');
    
    try {
      const profile = await db.getHealthProfile();
      const allergyProfile = profile.sensitivities || [];
      const pincode = profile.basicInfo?.pincode || '';

      // Try to get fresh location if we don't have it
      let coords = userCoords;
      if (!coords && navigator.geolocation) {
        try {
          coords = await new Promise((res, rej) => 
            navigator.geolocation.getCurrentPosition(
              p => res({ lat: p.coords.latitude, lon: p.coords.longitude }),
              rej,
              { timeout: 3000 }
            )
          );
        } catch { /* use pincode fallback */ }
      }

      const resolvePayload = validMeds.map(m => ({
        name: m.name,
        strength: m.strength,
        form: m.form || 'unknown',
        frequency: m.frequency,
        duration: m.duration ? `${m.duration} days` : undefined,
        name_for_matching: m.name_for_matching
      }));

      // Preserve dual-OCR consensus state keyed by medicine name
      // so TransparencyCard can show ✦ Dual-verified / ⚠ Conflict badges
      const ocrConsensusMap = {};
      validMeds.forEach(m => {
        if (m.resolution_state || m._dual) {
          ocrConsensusMap[m.name] = {
            resolution_state: m.resolution_state || null,
            raw_groq: m.raw_groq || null,
            raw_qwen: m.raw_qwen || null,
            consensus_score: m.consensus_score || null,
            disagreement_note: m.disagreement_note || null,
          };
        }
      });
      
      const response = await api.resolveMedicines(resolvePayload, symptoms, pincode, allergyProfile, coords?.lat, coords?.lon);
      
      setLoading(false);
      navigate('/card', { 
        state: { 
          symptoms, 
          resolvedResults: response.results,
          interactionCheck: response.interaction_check,
          dataSources: response.data_sources,
          ocrConsensusMap  // passes dual-OCR state through to TransparencyCard
        } 
      });
    } catch (err) {
      console.error("RESOLVE ERROR:", err);
      setError(err.message || t('correction.analyzeError'));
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
        <button className="back-btn" onClick={() => navigate(-1)} aria-label={t('common.goBack')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>{t('correction.pageTitle')}</h2>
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
            <h3 style={{ fontSize: '1.25rem', fontWeight: 700, marginBottom: 8 }}>{t('correction.allVerifiedTitle')}</h3>
            <p style={{ fontSize: '0.9rem', color: 'var(--color-text-muted)', lineHeight: 1.5, marginBottom: 24 }}>
              {t('correction.allVerifiedBody')}
            </p>
            <button className="btn btn-primary btn-full" onClick={handleVerify} disabled={loading} style={{ padding: '16px' }}>
              {loading ? (
                <><Loader2 size={16} className="spinner" /> {t('correction.analyzing')}</>
              ) : (
                <>{t('correction.viewCardBtn')} <ArrowRight size={18} /></>
              )}
            </button>
          </div>
        ) : (
          /* Wizard interface for medicines needing correction */
          <div>
            <div className="wizard-progress-bar" style={{ display: 'flex', justifyBetween: 'space-between', alignItems: 'center', marginBottom: 16 }}>
              <span style={{ fontSize: '0.85rem', fontWeight: 700, color: 'var(--color-text-muted)' }}>
                {t('correction.progress', { index: currentIndex + 1, total: medicines.length })}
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
                  <span style={{ fontSize: '0.7rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-light)', marginBottom: 8 }}>{t('correction.scannedSnippet')}</span>
                  <div style={{ fontFamily: '"Instrument Serif", Georgia, serif', fontSize: '1.5rem', fontStyle: 'italic', letterSpacing: '0.05em', color: 'var(--color-text-muted)', textDecoration: currentMed.illegible ? 'line-through' : 'none' }}>
                    {currentMed.illegible ? t('correction.illegible') : currentMed.name || "Augmentin 625 Duo"}
                  </div>
                </div>

                <div className="correction-card-header" style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <ConfidenceTag level={currentMed.confidence || 'HIGH'} />
                  <SourceTag source={t('correction.sourceOcr')} date={t('correction.sourceDate')} />
                </div>

                <div className="correction-card-body">
                  <div className="med-input-row" style={{ marginBottom: 12 }}>
                    <label className="med-input-label">{t('correction.labelMedicineName')}</label>
                    <input 
                      className={`med-input ${currentMed.confidence === 'LOW' ? 'needs-review' : ''}`}
                      value={currentMed.name || ''} 
                      onChange={e => updateMed(currentMed.id, 'name', e.target.value)}
                      placeholder={t('correction.placeholderName')}
                    />
                  </div>

                  <div className="med-details-row" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginBottom: 16 }}>
                    <div className="med-input-row">
                      <label className="med-input-label">{t('correction.labelStrength')}</label>
                      <input 
                        className="med-input"
                        value={currentMed.strength || ''} 
                        onChange={e => updateMed(currentMed.id, 'strength', e.target.value)}
                        placeholder={t('correction.placeholderStrength')}
                      />
                    </div>
                    <div className="med-input-row">
                      <label className="med-input-label">{t('correction.labelDuration')}</label>
                      <input 
                        className="med-input"
                        type="number"
                        value={currentMed.duration || ''} 
                        onChange={e => updateMed(currentMed.id, 'duration', e.target.value)}
                        placeholder={t('correction.placeholderDuration')}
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
                      <ArrowLeft size={16} /> {t('correction.back')}
                    </button>
                    <button 
                      className="btn btn-primary btn-sm" 
                      onClick={handleNext} 
                      style={{ flex: 1.5 }}
                    >
                      {currentIndex === medicines.length - 1 ? t('correction.finish') : t('correction.confirm')} <ArrowRight size={16} />
                    </button>
                  </div>

                  <button 
                    className="remove-med-btn" 
                    onClick={() => removeMed(currentMed.id)}
                    style={{ width: '100%', borderRadius: 10, padding: 8, marginTop: 12, fontSize: '0.8rem', height: 'auto', background: 'transparent', color: 'var(--color-alert)' }}
                  >
                    {t('correction.deleteBtn')}
                  </button>
                </div>
              </div>
            )}

            <button className="add-med-btn fade-in-up" onClick={addMed} style={{ marginTop: 16, width: '100%' }}>
              <Plus size={16} /> {t('correction.addMissingBtn')}
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

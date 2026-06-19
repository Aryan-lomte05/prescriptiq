import React, { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, ArrowRight, CheckCircle2, AlertCircle, Plus, Loader2 } from 'lucide-react';
import { api } from '../lib/api';
import { db } from '../lib/db';
import './CorrectionScreen.css';

export const CorrectionScreen = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const symptoms = location.state?.symptoms || [];
  const rawMedicines = location.state?.rawMedicines || [];

  const [medicines, setMedicines] = useState(rawMedicines.map((m, i) => ({ ...m, id: i })));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const updateMed = (id, field, value) => {
    setMedicines(meds => meds.map(m => m.id === id ? { ...m, [field]: value } : m));
  };

  const removeMed = (id) => {
    setMedicines(meds => meds.filter(m => m.id !== id));
  };

  const addMed = () => {
    setMedicines([...medicines, { id: Date.now(), name: '', strength: '', frequency: '', duration: '', confidence: 'HIGH' }]);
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

  return (
    <div className="correction-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate(-1)}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Verify Medicines</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="correction-content">
        <div className="correction-hero fade-in-up">
          <p>Please review and correct any spelling mistakes from the scan.</p>
        </div>

        {error && (
          <div style={{ background: 'var(--color-alert-light)', padding: 12, borderRadius: 12, color: 'var(--color-alert)', fontSize: '0.875rem' }}>
            {error}
          </div>
        )}

        <div className="correction-list">
          {medicines.map((med, idx) => {
            const isLow = med.confidence === 'LOW';
            return (
              <div key={med.id} className="correction-card fade-in-up" style={{ animationDelay: `${idx * 0.1}s` }}>
                <div className="correction-card-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <span className="med-index">{idx + 1}</span>
                    <span style={{ fontSize: '0.9375rem', fontWeight: 600 }}>Medicine {idx + 1}</span>
                  </div>
                  {med.confidence && (
                    <div className={`confidence-tag confidence-${med.confidence.toLowerCase()}`}>
                      {isLow ? <AlertCircle size={12} /> : <CheckCircle2 size={12} />}
                      {med.confidence} CONFIDENCE
                    </div>
                  )}
                </div>
                
                <div className="correction-card-body">
                  <div className="med-input-row">
                    <label className="med-input-label">Medicine Name</label>
                    <input 
                      className={`med-input ${isLow ? 'needs-review' : ''}`}
                      value={med.name || ''} 
                      onChange={e => updateMed(med.id, 'name', e.target.value)}
                      placeholder="e.g. Paracetamol 500mg"
                    />
                  </div>
                  
                  <div className="med-details-row">
                    <div className="med-input-row">
                      <label className="med-input-label">Strength (optional)</label>
                      <input 
                        className="med-input"
                        value={med.strength || ''} 
                        onChange={e => updateMed(med.id, 'strength', e.target.value)}
                        placeholder="e.g. 500mg"
                      />
                    </div>
                    <div className="med-input-row">
                      <label className="med-input-label">Days</label>
                      <input 
                        className="med-input"
                        type="number"
                        value={med.duration || ''} 
                        onChange={e => updateMed(med.id, 'duration', e.target.value)}
                        placeholder="e.g. 5"
                      />
                    </div>
                  </div>
                  
                  <button className="remove-med-btn" onClick={() => removeMed(med.id)}>Remove Medicine</button>
                </div>
              </div>
            );
          })}
          
          <button className="add-med-btn fade-in-up" onClick={addMed} style={{ animationDelay: `${medicines.length * 0.1}s` }}>
            <Plus size={18} /> Add Missing Medicine
          </button>
        </div>
      </div>

      <div className="correction-footer">
        <button className="btn btn-primary btn-full" onClick={handleVerify} disabled={loading} style={{ fontSize: '1.0625rem', padding: 16 }}>
          {loading ? (
            <><Loader2 size={20} className="spinner" /> Analyzing Alternatives...</>
          ) : (
            <>View Transparency Card <ArrowRight size={20} /></>
          )}
        </button>
      </div>
    </div>
  );
};

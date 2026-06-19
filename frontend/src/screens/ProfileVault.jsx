import React, { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronDown, ChevronUp, Shield, Share2, Plus, X, Copy, Check } from 'lucide-react';
import { useAppState } from '../hooks/useAppState';
import './ProfileVault.css';

const COMMON_SENSITIVITIES = [
  'Penicillin', 'Sulfa drugs', 'Aspirin / NSAIDs', 'Codeine', 'Tetracyclines',
  'Fluoroquinolones', 'ACE inhibitors', 'Iodine / Contrast dye', 'Latex',
  'Cephalosporins', 'Erythromycin', 'Metronidazole',
];

function Section({ title, count, children, defaultOpen = false, id }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="vault-section">
      <button
        className="vault-section-header"
        onClick={() => setOpen(o => !o)}
        aria-expanded={open}
        aria-controls={id}
        id={`${id}-btn`}
      >
        <div className="vsh-left">
          <span className="vsh-title">{title}</span>
          {count !== undefined && count > 0 && <span className="vsh-count">{count}</span>}
        </div>
        {open ? <ChevronUp size={18} color="var(--color-text-muted)" /> : <ChevronDown size={18} color="var(--color-text-muted)" />}
      </button>
      {open && (
        <div className="vault-section-body" id={id} role="region" aria-labelledby={`${id}-btn`}>
          {children}
        </div>
      )}
    </div>
  );
}

function SensitivityInput({ value, onChange, onAdd, placeholder }) {
  const [showSuggestions, setShowSuggestions] = useState(false);
  const inputRef = useRef(null);

  const filtered = value.length > 0
    ? COMMON_SENSITIVITIES.filter(s => s.toLowerCase().includes(value.toLowerCase()) && s.toLowerCase() !== value.toLowerCase())
    : COMMON_SENSITIVITIES.filter(s => !s.toLowerCase().startsWith(value.toLowerCase().slice(0, 1) || 'z'));

  const handleSelect = (suggestion) => {
    onChange(suggestion);
    setShowSuggestions(false);
    onAdd(suggestion);
  };

  return (
    <div className="autocomplete-wrap">
      <div className="add-field-row">
        <input
          ref={inputRef}
          className="add-field-input"
          placeholder={placeholder}
          value={value}
          onChange={e => { onChange(e.target.value); setShowSuggestions(true); }}
          onFocus={() => setShowSuggestions(true)}
          onBlur={() => setTimeout(() => setShowSuggestions(false), 150)}
          onKeyDown={e => { if (e.key === 'Enter') { onAdd(value); setShowSuggestions(false); } }}
          autoComplete="off"
        />
        <button className="add-btn-inline" onClick={() => { onAdd(value); setShowSuggestions(false); }}>
          <Plus size={14} style={{ marginRight: 4 }} />Add
        </button>
      </div>
      {showSuggestions && filtered.length > 0 && (
        <div className="autocomplete-dropdown" role="listbox" aria-label="Sensitivity suggestions">
          {filtered.slice(0, 6).map((s, i) => (
            <button
              key={i}
              className="autocomplete-option"
              role="option"
              onMouseDown={() => handleSelect(s)}
            >
              {s}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export const ProfileVault = () => {
  const navigate = useNavigate();
  const { profile, updateProfile } = useAppState();

  const [newSensitivity, setNewSensitivity] = useState('');
  const [newCondition, setNewCondition] = useState('');
  const [newMedicine, setNewMedicine] = useState('');
  const [shareStatus, setShareStatus] = useState('idle'); // 'idle' | 'copied' | 'shared'

  const sensitivities = profile?.sensitivities || [];
  const conditions = profile?.chronicConditions || [];
  const currentMeds = profile?.currentMedicines || [];
  const basicInfo = profile?.basicInfo || {};
  const emergency = profile?.emergencyContact || {};

  const save = (patch) => updateProfile({ ...profile, ...patch });

  const addSensitivity = (val) => {
    const trimmed = (val || newSensitivity).trim();
    if (!trimmed || sensitivities.includes(trimmed)) { setNewSensitivity(''); return; }
    save({ sensitivities: [...sensitivities, trimmed] });
    setNewSensitivity('');
  };

  const removeSensitivity = (idx) => save({ sensitivities: sensitivities.filter((_, i) => i !== idx) });

  const addCondition = () => {
    const trimmed = newCondition.trim();
    if (!trimmed) return;
    save({ chronicConditions: [...conditions, trimmed] });
    setNewCondition('');
  };

  const removeCondition = (idx) => save({ chronicConditions: conditions.filter((_, i) => i !== idx) });

  const addMedicine = () => {
    const trimmed = newMedicine.trim();
    if (!trimmed) return;
    save({ currentMedicines: [...currentMeds, trimmed] });
    setNewMedicine('');
  };

  const removeMedicine = (idx) => save({ currentMedicines: currentMeds.filter((_, i) => i !== idx) });

  const updateBasicInfo = (field, value) => save({ basicInfo: { ...basicInfo, [field]: value } });
  const updateEmergency = (field, value) => save({ emergencyContact: { ...emergency, [field]: value } });

  // Build profile card text
  const buildProfileCardText = () => {
    const today = new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
    const name = basicInfo.name || 'Patient';
    const lines = [
      `HEALTH PROFILE — ${name}`,
      `Date: ${today}`,
      '',
      sensitivities.length > 0 ? `Declared Sensitivities: ${sensitivities.join(', ')}` : 'No declared sensitivities',
      conditions.length > 0 ? `Chronic Conditions: ${conditions.join(', ')}` : 'No chronic conditions declared',
      currentMeds.length > 0 ? `Current Medications: ${currentMeds.join(', ')}` : 'No long-term medications declared',
      basicInfo.bloodGroup ? `Blood Group: ${basicInfo.bloodGroup}` : '',
      basicInfo.age ? `Age: ${basicInfo.age}` : '',
      basicInfo.weight ? `Weight: ${basicInfo.weight} kg` : '',
      emergency.name ? `Emergency Contact: ${emergency.name}${emergency.phone ? ` — ${emergency.phone}` : ''}` : '',
      '',
      '---',
      'Generated by PrescriptIQ from patient-declared information only.',
      'This is not a clinical document.',
      '',
      'PrescriptIQ presents publicly available information from NPPA, PMBJP, and published healthcare literature.',
      'It does not provide diagnosis, clinical recommendations, or medicine substitution guidance.',
      'Always consult a licensed medical practitioner for healthcare decisions.',
    ].filter(Boolean);
    return lines.join('\n');
  };

  const handleShareProfileCard = async () => {
    const text = buildProfileCardText();
    const name = basicInfo.name || 'Patient';

    try {
      if (navigator.share) {
        await navigator.share({
          title: `Health Profile — ${name}`,
          text,
        });
        setShareStatus('shared');
      } else {
        await navigator.clipboard.writeText(text);
        setShareStatus('copied');
      }
    } catch {
      // User cancelled or not supported — fall back to clipboard
      try {
        await navigator.clipboard.writeText(text);
        setShareStatus('copied');
      } catch {
        setShareStatus('idle');
      }
    }

    setTimeout(() => setShareStatus('idle'), 2500);
  };

  return (
    <div className="vault-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label="Go back">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Health Profile</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="vault-content">
        {/* Privacy note */}
        <div className="privacy-note">
          <Shield size={20} color="var(--color-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
          <p>
            All profile data is stored on your device. It is used only to check your declared sensitivities against
            publicly available composition data. Nothing is shared without your explicit action.
          </p>
        </div>

        {/* Sensitivities & Allergies */}
        <Section title="Sensitivities & Allergies" count={sensitivities.length} defaultOpen id="vault-sensitivities">
          {sensitivities.length > 0 && (
            <div className="chip-list">
              {sensitivities.map((s, i) => (
                <span key={i} className="sensitivity-chip">
                  {s}
                  <button
                    className="chip-remove-btn"
                    onClick={() => removeSensitivity(i)}
                    aria-label={`Remove ${s}`}
                  >
                    <X size={11} strokeWidth={3} />
                  </button>
                </span>
              ))}
            </div>
          )}
          {sensitivities.length === 0 && (
            <p className="section-placeholder">No sensitivities added yet. Add them to receive alerts when prescribed medicines overlap.</p>
          )}
          <SensitivityInput
            value={newSensitivity}
            onChange={setNewSensitivity}
            onAdd={addSensitivity}
            placeholder="e.g. Penicillin, NSAIDs…"
          />
        </Section>

        {/* Current Long-term Medicines */}
        <Section title="Current Long-term Medicines" count={currentMeds.length} id="vault-medicines">
          {currentMeds.length > 0 && (
            <div className="chip-list">
              {currentMeds.map((m, i) => (
                <span key={i} className="medicine-chip">
                  {m}
                  <button className="chip-remove-btn" onClick={() => removeMedicine(i)} aria-label={`Remove ${m}`}>
                    <X size={11} strokeWidth={3} />
                  </button>
                </span>
              ))}
            </div>
          )}
          {currentMeds.length === 0 && <p className="section-placeholder">No long-term medicines added.</p>}
          <div className="add-field-row">
            <input
              className="add-field-input"
              placeholder="e.g. Metformin 500mg BD"
              value={newMedicine}
              onChange={e => setNewMedicine(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addMedicine()}
            />
            <button className="add-btn-inline" onClick={addMedicine}>
              <Plus size={14} style={{ marginRight: 4 }} />Add
            </button>
          </div>
        </Section>

        {/* Chronic Conditions */}
        <Section title="Chronic Conditions" count={conditions.length} id="vault-conditions">
          {conditions.length > 0 && (
            <div className="chip-list">
              {conditions.map((c, i) => (
                <span key={i} className="condition-chip">
                  {c}
                  <button className="chip-remove-btn" onClick={() => removeCondition(i)} aria-label={`Remove ${c}`}>
                    <X size={11} strokeWidth={3} />
                  </button>
                </span>
              ))}
            </div>
          )}
          {conditions.length === 0 && <p className="section-placeholder">No conditions added.</p>}
          <div className="add-field-row">
            <input
              className="add-field-input"
              placeholder="e.g. Type 2 Diabetes"
              value={newCondition}
              onChange={e => setNewCondition(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addCondition()}
            />
            <button className="add-btn-inline" onClick={addCondition}>
              <Plus size={14} style={{ marginRight: 4 }} />Add
            </button>
          </div>
        </Section>

        {/* Basic Info */}
        <Section title="Basic Info" id="vault-basic">
          <div className="basic-info-grid">
            <div className="info-group">
              <label htmlFor="vault-name">Full Name</label>
              <input
                id="vault-name"
                value={basicInfo.name || ''}
                onChange={e => updateBasicInfo('name', e.target.value)}
                placeholder="Your name"
              />
            </div>
            <div className="info-group">
              <label htmlFor="vault-age">Age</label>
              <input
                id="vault-age"
                type="number"
                value={basicInfo.age || ''}
                onChange={e => updateBasicInfo('age', e.target.value)}
                placeholder="e.g. 34"
                min={1}
                max={120}
              />
            </div>
            <div className="info-group">
              <label htmlFor="vault-gender">Gender</label>
              <select
                id="vault-gender"
                value={basicInfo.gender || ''}
                onChange={e => updateBasicInfo('gender', e.target.value)}
              >
                <option value="">Select</option>
                <option value="Male">Male</option>
                <option value="Female">Female</option>
                <option value="Other">Other</option>
              </select>
            </div>
            <div className="info-group">
              <label htmlFor="vault-weight">Weight (kg)</label>
              <input
                id="vault-weight"
                type="number"
                value={basicInfo.weight || ''}
                onChange={e => updateBasicInfo('weight', e.target.value)}
                placeholder="e.g. 68"
                min={1}
              />
            </div>
            <div className="info-group">
              <label htmlFor="vault-blood">Blood Group</label>
              <select
                id="vault-blood"
                value={basicInfo.bloodGroup || ''}
                onChange={e => updateBasicInfo('bloodGroup', e.target.value)}
              >
                <option value="">Select</option>
                {['A+', 'A−', 'B+', 'B−', 'AB+', 'AB−', 'O+', 'O−'].map(g => (
                  <option key={g} value={g}>{g}</option>
                ))}
              </select>
            </div>
            <div className="info-group">
              <label htmlFor="vault-pincode">Pincode</label>
              <input
                id="vault-pincode"
                value={basicInfo.pincode || ''}
                onChange={e => updateBasicInfo('pincode', e.target.value)}
                placeholder="e.g. 400028"
                maxLength={6}
                inputMode="numeric"
              />
            </div>
          </div>
        </Section>

        {/* Emergency Contact */}
        <Section title="Emergency Contact" id="vault-emergency">
          <div className="basic-info-grid">
            <div className="info-group">
              <label htmlFor="vault-ec-name">Name</label>
              <input
                id="vault-ec-name"
                value={emergency.name || ''}
                onChange={e => updateEmergency('name', e.target.value)}
                placeholder="Contact name"
              />
            </div>
            <div className="info-group">
              <label htmlFor="vault-ec-phone">Phone</label>
              <input
                id="vault-ec-phone"
                type="tel"
                value={emergency.phone || ''}
                onChange={e => updateEmergency('phone', e.target.value)}
                placeholder="+91 XXXXXXXXXX"
                inputMode="tel"
              />
            </div>
          </div>
        </Section>

        {/* Caretaker Access Navigation Card */}
        <div 
          className="vault-section caretaker-nav-card"
          onClick={() => navigate('/profile/caretaker')}
          role="button"
          style={{
            cursor: 'pointer',
            padding: '16px 20px',
            background: 'var(--color-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: 'var(--radius-card)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            marginTop: 16,
            transition: 'all var(--transition-base)',
            boxShadow: 'var(--shadow-sm)'
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
            <span style={{ fontSize: '0.9375rem', fontWeight: 700, color: 'var(--color-text-main)' }}>Caretaker Access</span>
            <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>Share schedule and dose reminder alerts</span>
          </div>
          <span style={{ fontSize: '1rem', color: 'var(--color-primary)', fontWeight: 'bold' }}>➔</span>
        </div>
      </div>

      <div className="vault-footer">
        <button
          className={`btn btn-primary btn-full share-card-btn ${shareStatus !== 'idle' ? 'share-card-btn--success' : ''}`}
          onClick={handleShareProfileCard}
          disabled={shareStatus !== 'idle'}
        >
          {shareStatus === 'idle' && <><Share2 size={17} /> Share Profile Card</>}
          {shareStatus === 'copied' && <><Copy size={17} /> Copied to clipboard!</>}
          {shareStatus === 'shared' && <><Check size={17} /> Shared successfully</>}
        </button>
        <p className="vault-disclaimer">
          Generated by PrescriptIQ from patient-declared information only. This is not a clinical document.
        </p>
      </div>
    </div>
  );
};

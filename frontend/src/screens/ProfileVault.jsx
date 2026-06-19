import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, ChevronDown, ChevronUp, Shield, Share2, Plus } from 'lucide-react';
import { useAppState } from '../hooks/useAppState';
import { useTranslation } from '../lib/i18n';
import './ProfileVault.css';

function Section({ title, count, children, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="vault-section">
      <div className="vault-section-header" onClick={() => setOpen(o => !o)} role="button" aria-expanded={open}>
        <div className="vsh-left">
          <span className="vsh-title">{title}</span>
          {count !== undefined && <span className="vsh-count">{count}</span>}
        </div>
        {open ? <ChevronUp size={18} color="var(--color-text-muted)" /> : <ChevronDown size={18} color="var(--color-text-muted)" />}
      </div>
      {open && <div className="vault-section-body">{children}</div>}
    </div>
  );
}

export const ProfileVault = () => {
  const navigate = useNavigate();
  const { profile, updateProfile } = useAppState();
  const { t } = useTranslation();

  const [newSensitivity, setNewSensitivity] = useState('');
  const [newCondition, setNewCondition] = useState('');
  const [newMedicine, setNewMedicine] = useState('');

  const sensitivities = profile?.sensitivities || [];
  const conditions = profile?.chronicConditions || [];
  const currentMeds = profile?.currentMedicines || [];
  const basicInfo = profile?.basicInfo || {};
  const emergency = profile?.emergencyContact || {};

  const save = (patch) => updateProfile({ ...profile, ...patch });

  const addSensitivity = () => {
    const trimmed = newSensitivity.trim();
    if (!trimmed) return;
    save({ sensitivities: [...sensitivities, trimmed] });
    setNewSensitivity('');
  };

  const removeSensitivity = (idx) => {
    save({ sensitivities: sensitivities.filter((_, i) => i !== idx) });
  };

  const addCondition = () => {
    const trimmed = newCondition.trim();
    if (!trimmed) return;
    save({ chronicConditions: [...conditions, trimmed] });
    setNewCondition('');
  };

  const removeCondition = (idx) => {
    save({ chronicConditions: conditions.filter((_, i) => i !== idx) });
  };

  const addMedicine = () => {
    const trimmed = newMedicine.trim();
    if (!trimmed) return;
    save({ currentMedicines: [...currentMeds, trimmed] });
    setNewMedicine('');
  };

  const removeMedicine = (idx) => {
    save({ currentMedicines: currentMeds.filter((_, i) => i !== idx) });
  };

  const updateBasicInfo = (field, value) => {
    save({ basicInfo: { ...basicInfo, [field]: value } });
  };

  const updateEmergency = (field, value) => {
    save({ emergencyContact: { ...emergency, [field]: value } });
  };

  return (
    <div className="vault-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>{t('profile.title')}</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="vault-content">
        <div className="privacy-note">
          <Shield size={20} color="var(--color-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
          <p>{t('profile.privacyNotice')}</p>
        </div>

        {/* Sensitivities */}
        <Section title={t('profile.sensitivitiesTitle')} count={sensitivities.length} defaultOpen>
          {sensitivities.map((s, i) => (
            <div key={i} className="item-row">
              <span className="item-row-name">{s}</span>
              <button className="remove-btn" onClick={() => removeSensitivity(i)}>{t('profile.removeBtn')}</button>
            </div>
          ))}
          {sensitivities.length === 0 && <p className="section-placeholder">{t('profile.noSensitivities')}</p>}
          <div className="add-field-row">
            <input
              className="add-field-input"
              placeholder={t('profile.placeholderSensitivities')}
              value={newSensitivity}
              onChange={e => setNewSensitivity(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addSensitivity()}
            />
            <button className="add-btn-inline" onClick={addSensitivity}>
              <Plus size={14} style={{ display: 'inline', marginRight: 4 }} />{t('profile.addBtn')}
            </button>
          </div>
        </Section>

        {/* Long-term Medicines */}
        <Section title={t('profile.medsTitle')} count={currentMeds.length}>
          {currentMeds.map((m, i) => (
            <div key={i} className="item-row">
              <span className="item-row-name">{m}</span>
              <button className="remove-btn" onClick={() => removeMedicine(i)}>{t('profile.removeBtn')}</button>
            </div>
          ))}
          {currentMeds.length === 0 && <p className="section-placeholder">{t('profile.noMeds')}</p>}
          <div className="add-field-row">
            <input
              className="add-field-input"
              placeholder={t('profile.placeholderMeds')}
              value={newMedicine}
              onChange={e => setNewMedicine(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addMedicine()}
            />
            <button className="add-btn-inline" onClick={addMedicine}>
              <Plus size={14} style={{ display: 'inline', marginRight: 4 }} />{t('profile.addBtn')}
            </button>
          </div>
        </Section>

        {/* Chronic Conditions */}
        <Section title={t('profile.conditionsTitle')} count={conditions.length}>
          {conditions.map((c, i) => (
            <div key={i} className="item-row">
              <span className="item-row-name">{c}</span>
              <button className="remove-btn" onClick={() => removeCondition(i)}>{t('profile.removeBtn')}</button>
            </div>
          ))}
          {conditions.length === 0 && <p className="section-placeholder">{t('profile.noConditions')}</p>}
          <div className="add-field-row">
            <input
              className="add-field-input"
              placeholder={t('profile.placeholderConditions')}
              value={newCondition}
              onChange={e => setNewCondition(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addCondition()}
            />
            <button className="add-btn-inline" onClick={addCondition}>
              <Plus size={14} style={{ display: 'inline', marginRight: 4 }} />{t('profile.addBtn')}
            </button>
          </div>
        </Section>

        {/* Basic Info */}
        <Section title={t('profile.basicInfoTitle')}>
          <div className="basic-info-grid">
            <div className="info-group">
              <label>{t('profile.labelFullName')}</label>
              <input
                value={basicInfo.name || ''}
                onChange={e => updateBasicInfo('name', e.target.value)}
                placeholder={t('profile.placeholderName')}
              />
            </div>
            <div className="info-group">
              <label>{t('profile.labelAge')}</label>
              <input
                type="number"
                value={basicInfo.age || ''}
                onChange={e => updateBasicInfo('age', e.target.value)}
                placeholder={t('profile.placeholderAge')}
              />
            </div>
            <div className="info-group">
              <label>{t('profile.labelGender')}</label>
              <select
                value={basicInfo.gender || ''}
                onChange={e => updateBasicInfo('gender', e.target.value)}
                style={{ padding: '10px 12px', borderRadius: 12 }}
              >
                <option value="">{t('profile.genderSelect')}</option>
                <option value="Male">{t('profile.genderMale')}</option>
                <option value="Female">{t('profile.genderFemale')}</option>
                <option value="Other">{t('profile.genderOther')}</option>
              </select>
            </div>
            <div className="info-group">
              <label>{t('profile.labelPincode')}</label>
              <input
                value={basicInfo.pincode || ''}
                onChange={e => updateBasicInfo('pincode', e.target.value)}
                placeholder={t('profile.placeholderPincode')}
                maxLength={6}
              />
            </div>
          </div>
        </Section>

        {/* Emergency Contact */}
        <Section title={t('profile.emergencyTitle')}>
          <div className="basic-info-grid">
            <div className="info-group">
              <label>{t('profile.labelName')}</label>
              <input
                value={emergency.name || ''}
                onChange={e => updateEmergency('name', e.target.value)}
                placeholder={t('profile.placeholderContactName')}
              />
            </div>
            <div className="info-group">
              <label>{t('profile.labelPhone')}</label>
              <input
                type="tel"
                value={emergency.phone || ''}
                onChange={e => updateEmergency('phone', e.target.value)}
                placeholder={t('profile.placeholderPhone')}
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
            <span style={{ fontSize: '0.9375rem', fontWeight: 700, color: 'var(--color-text-main)' }}>{t('profile.caretakerTitle')}</span>
            <span style={{ fontSize: '0.8125rem', color: 'var(--color-text-muted)' }}>{t('profile.caretakerDesc')}</span>
          </div>
          <span style={{ fontSize: '1rem', color: 'var(--color-primary)', fontWeight: 'bold' }}>➔</span>
        </div>
      </div>

      <div className="vault-footer">
        <button className="btn btn-primary btn-full" onClick={() => alert(t('profile.shareCardAlert'))}>
          <Share2 size={17} /> {t('profile.shareCardBtn')}
        </button>
        <p className="vault-disclaimer">
          {t('profile.footerDisclaimer')}
        </p>
      </div>
    </div>
  );
};

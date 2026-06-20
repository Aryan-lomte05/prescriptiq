// TODO: Caretaker linking requires backend account-linking support that does not 
// yet exist. This UI is built against a mock/local data shape. Confirm with 
// backend team (Aryan/Hussain) before wiring real invite/accept logic.
//
// TODO: Missed-dose dispatch requires push-notification/service-worker trigger. 
// Grace-period duration must be aligned with the backend team.

import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Shield, UserPlus, Trash2, Send, CheckCircle2 } from 'lucide-react';
import * as idb from 'idb-keyval';
import { useAppState } from '../hooks/useAppState';
import { useTranslation } from '../lib/i18n';
import './CaretakerAccess.css';

export const CaretakerAccess = () => {
  const navigate = useNavigate();
  const { profile } = useAppState();
  const { t } = useTranslation();

  const [alertEnabled, setAlertEnabled] = useState(false);
  const [caretakers, setCaretakers] = useState([
    { id: '1', name: 'Ramesh Duggal', email: 'ramesh.d@example.com', linkedAt: '2026-06-01' }
  ]);
  const [inviteName, setInviteName] = useState('');
  const [inviteEmail, setInviteEmail] = useState('');
  const [pendingInvites, setPendingInvites] = useState([]);
  const [justGeneratedCode, setJustGeneratedCode] = useState('');

  // Patient name resolution for notification preview
  const patientName = profile?.basicInfo?.name ? profile.basicInfo.name.split(' ')[0] : 'Patient';

  // Sync alert toggle from IndexedDB
  useEffect(() => {
    const loadSettings = async () => {
      const storedAlert = await idb.get('prescriptiq_caretaker_missed_dose_alert');
      if (storedAlert !== undefined) {
        setAlertEnabled(storedAlert);
      }
      
      const storedCaretakers = await idb.get('prescriptiq_linked_caretakers');
      if (storedCaretakers) {
        setCaretakers(storedCaretakers);
      }

      const storedInvites = await idb.get('prescriptiq_pending_invites');
      if (storedInvites) {
        setPendingInvites(storedInvites);
      }
    };
    loadSettings();
  }, []);

  const handleToggleAlert = async (e) => {
    const val = e.target.checked;
    setAlertEnabled(val);
    await idb.set('prescriptiq_caretaker_missed_dose_alert', val);
  };

  const generateInvite = async (e) => {
    e.preventDefault();
    if (!inviteName.trim() || !inviteEmail.trim()) return;

    const randomCode = `CARE-${Math.floor(1000 + Math.random() * 9000)}-IQ`;
    const newInvite = {
      id: Date.now().toString(),
      name: inviteName.trim(),
      email: inviteEmail.trim(),
      code: randomCode,
      createdAt: new Date().toISOString().split('T')[0]
    };

    const updatedInvites = [...pendingInvites, newInvite];
    setPendingInvites(updatedInvites);
    await idb.set('prescriptiq_pending_invites', updatedInvites);
    setJustGeneratedCode(randomCode);

    // Reset form fields
    setInviteName('');
    setInviteEmail('');
  };

  const handleRevokeCaretaker = async (id) => {
    const updated = caretakers.filter(c => c.id !== id);
    setCaretakers(updated);
    await idb.set('prescriptiq_linked_caretakers', updated);
  };

  const handleCancelInvite = async (id) => {
    const updated = pendingInvites.filter(inv => inv.id !== id);
    setPendingInvites(updated);
    await idb.set('prescriptiq_pending_invites', updated);
    if (justGeneratedCode) setJustGeneratedCode('');
  };

  return (
    <div className="caretaker-access-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/profile')} aria-label={t('caretaker.backBtnAria')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>{t('caretaker.title')}</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="caretaker-content">
        {/* Permissions Overview Panel */}
        <div className="permissions-card card">
          <div className="permissions-header">
            <Shield size={20} color="var(--color-primary)" />
            <h3>{t('caretaker.permissionsTitle')}</h3>
          </div>
          <p className="permissions-intro">
            {t('caretaker.permissionsIntro')}
          </p>
          <div className="permissions-lists">
            <div className="permissions-list-section">
              <h4>{t('caretaker.canSeeTitle')}</h4>
              <ul>
                <li>{t('caretaker.canSeeItems.schedule')}</li>
                <li>{t('caretaker.canSeeItems.history')}</li>
                <li>{t('caretaker.canSeeItems.refills')}</li>
              </ul>
            </div>
            <div className="permissions-list-section">
              <h4>{t('caretaker.hiddenTitle')}</h4>
              <ul>
                <li>{t('caretaker.hiddenItems.symptoms')}</li>
                <li>{t('caretaker.hiddenItems.allergies')}</li>
                <li>{t('caretaker.hiddenItems.chronic')}</li>
                <li>{t('caretaker.hiddenItems.other')}</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Adherence Notification Alert Toggle */}
        <div className="adherence-alert-card card">
          <div className="toggle-container">
            <div>
              <h3>{t('caretaker.remindersTitle')}</h3>
              <p>{t('caretaker.remindersSub')}</p>
            </div>
            <label className="switch" htmlFor="adherence-switch">
              <input 
                id="adherence-switch"
                type="checkbox" 
                checked={alertEnabled}
                onChange={handleToggleAlert}
              />
              <span className="slider round"></span>
            </label>
          </div>

          {alertEnabled && (
            <div className="notification-preview">
              <div className="preview-label">{t('caretaker.alertPreviewTitle')}</div>
              <div className="preview-bubble">
                <div className="preview-title">{t('caretaker.alertPreviewHeader')}</div>
                <div className="preview-body">
                  {t('caretaker.alertPreviewText', { patientName })}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Linked Caretakers List */}
        <section className="caretaker-section">
          <h3>{t('caretaker.activeTitle')}</h3>
          {caretakers.length > 0 ? (
            <div className="caretaker-list">
              {caretakers.map(c => (
                <div key={c.id} className="caretaker-row card">
                  <div className="caretaker-info">
                    <span className="caretaker-name">{c.name}</span>
                    <span className="caretaker-email">{c.email}</span>
                    <span className="caretaker-date">{t('caretaker.linkedOn', { date: c.linkedAt })}</span>
                  </div>
                  <button 
                    className="revoke-btn" 
                    onClick={() => handleRevokeCaretaker(c.id)}
                    aria-label={t('caretaker.revokeAria', { name: c.name })}
                  >
                    <Trash2 size={16} /> {t('caretaker.revokeBtn')}
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-caretaker-box card">
              <p>{t('caretaker.noCaretakers')}</p>
            </div>
          )}
        </section>

        {/* Invitation Form */}
        <section className="caretaker-section">
          <h3>{t('caretaker.inviteTitle')}</h3>
          <form className="invite-form card" onSubmit={generateInvite}>
            <div className="form-group">
              <label htmlFor="invite-name">{t('caretaker.labelName')}</label>
              <input 
                id="invite-name"
                type="text" 
                placeholder={t('caretaker.placeholderName')} 
                value={inviteName}
                onChange={e => setInviteName(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="invite-email">{t('caretaker.labelEmail')}</label>
              <input 
                id="invite-email"
                type="email" 
                placeholder={t('caretaker.placeholderEmail')} 
                value={inviteEmail}
                onChange={e => setInviteEmail(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary invite-btn">
              <UserPlus size={16} /> {t('caretaker.generateInviteBtn')}
            </button>
          </form>

          {justGeneratedCode && (
            <div className="invite-code-card card">
              <div className="code-success">
                <CheckCircle2 size={18} color="var(--color-success)" />
                <span>{t('caretaker.inviteSuccess')}</span>
              </div>
              <div className="code-display">
                <code>{justGeneratedCode}</code>
              </div>
              <p className="code-instructions">
                {t('caretaker.codeInstructions')}
              </p>
            </div>
          )}

          {pendingInvites.length > 0 && (
            <div className="pending-invites">
              <h4 style={{ margin: '16px 0 8px' }}>{t('caretaker.pendingTitle')}</h4>
              {pendingInvites.map(inv => (
                <div key={inv.id} className="pending-row card">
                  <div className="pending-info">
                    <span className="pending-name">{inv.name}</span>
                    <span className="pending-email">{inv.email}</span>
                    <span className="pending-code">{t('caretaker.pendingCode')}<code>{inv.code}</code></span>
                  </div>
                  <button 
                    className="btn btn-ghost btn-sm cancel-btn"
                    onClick={() => handleCancelInvite(inv.id)}
                  >
                    {t('caretaker.cancelBtn')}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
};

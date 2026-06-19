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
import './CaretakerAccess.css';

export const CaretakerAccess = () => {
  const navigate = useNavigate();
  const { profile } = useAppState();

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
        <button className="back-btn" onClick={() => navigate('/profile')} aria-label="Back to Profile">
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.5rem' }}>Caretaker Access</h2>
        <div style={{ width: 40 }} />
      </div>

      <div className="caretaker-content">
        {/* Permissions Overview Panel */}
        <div className="permissions-card card">
          <div className="permissions-header">
            <Shield size={20} color="var(--color-primary)" />
            <h3>Read-Only Access Limits</h3>
          </div>
          <p className="permissions-intro">
            To coordinate support while protecting your privacy, linked caretakers are granted restricted access:
          </p>
          <div className="permissions-lists">
            <div className="permissions-list-section">
              <h4>What they CAN see</h4>
              <ul>
                <li>Medicine course schedule</li>
                <li>Dose adherence history timeline</li>
                <li>Upcoming medicine refill reminders</li>
              </ul>
            </div>
            <div className="permissions-list-section">
              <h4>What is strictly HIDDEN</h4>
              <ul>
                <li>Symptom logs and voice intake notes</li>
                <li>Drug composition allergy/sensitivity profiles</li>
                <li>Long-term conditions and age/gender data</li>
                <li>Other profile files and records</li>
              </ul>
            </div>
          </div>
        </div>

        {/* Adherence Notification Alert Toggle */}
        <div className="adherence-alert-card card">
          <div className="toggle-container">
            <div>
              <h3>Dose Reminders</h3>
              <p>Send an automated notification to caretakers if a dose is not marked as taken</p>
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
              <div className="preview-label">Caretaker Alert Preview</div>
              <div className="preview-bubble">
                <div className="preview-title">Adherence Alert</div>
                <div className="preview-body">
                  {patientName} hasn't marked their evening dose of Metformin as taken yet.
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Linked Caretakers List */}
        <section className="caretaker-section">
          <h3>Active Caretakers</h3>
          {caretakers.length > 0 ? (
            <div className="caretaker-list">
              {caretakers.map(c => (
                <div key={c.id} className="caretaker-row card">
                  <div className="caretaker-info">
                    <span className="caretaker-name">{c.name}</span>
                    <span className="caretaker-email">{c.email}</span>
                    <span className="caretaker-date">Linked on {c.linkedAt}</span>
                  </div>
                  <button 
                    className="revoke-btn" 
                    onClick={() => handleRevokeCaretaker(c.id)}
                    aria-label={`Revoke access for ${c.name}`}
                  >
                    <Trash2 size={16} /> Revoke
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-caretaker-box card">
              <p>No caretakers are linked to your profile.</p>
            </div>
          )}
        </section>

        {/* Invitation Form */}
        <section className="caretaker-section">
          <h3>Invite Caretaker</h3>
          <form className="invite-form card" onSubmit={generateInvite}>
            <div className="form-group">
              <label htmlFor="invite-name">Caretaker Name</label>
              <input 
                id="invite-name"
                type="text" 
                placeholder="e.g. Ramesh Duggal" 
                value={inviteName}
                onChange={e => setInviteName(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label htmlFor="invite-email">Caretaker Email</label>
              <input 
                id="invite-email"
                type="email" 
                placeholder="e.g. ramesh@example.com" 
                value={inviteEmail}
                onChange={e => setInviteEmail(e.target.value)}
                required
              />
            </div>
            <button type="submit" className="btn btn-primary invite-btn">
              <UserPlus size={16} /> Generate Invite Code
            </button>
          </form>

          {justGeneratedCode && (
            <div className="invite-code-card card">
              <div className="code-success">
                <CheckCircle2 size={18} color="var(--color-success)" />
                <span>Invite code generated successfully!</span>
              </div>
              <div className="code-display">
                <code>{justGeneratedCode}</code>
              </div>
              <p className="code-instructions">
                Share this code with your caretaker. Note: This code is stored locally on this device as a mock pending invite.
              </p>
            </div>
          )}

          {pendingInvites.length > 0 && (
            <div className="pending-invites">
              <h4 style={{ margin: '16px 0 8px' }}>Pending Invitations</h4>
              {pendingInvites.map(inv => (
                <div key={inv.id} className="pending-row card">
                  <div className="pending-info">
                    <span className="pending-name">{inv.name}</span>
                    <span className="pending-email">{inv.email}</span>
                    <span className="pending-code">Code: <code>{inv.code}</code></span>
                  </div>
                  <button 
                    className="btn btn-ghost btn-sm cancel-btn"
                    onClick={() => handleCancelInvite(inv.id)}
                  >
                    Cancel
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

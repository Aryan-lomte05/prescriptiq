import React, { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, Share2, Download, MapPin, ChevronDown, ChevronUp, CheckCircle2, AlertTriangle, XCircle, Flag } from 'lucide-react';
import gsap from 'gsap';
import { api } from '../lib/api';
import { db } from '../lib/db';
import { useAppState } from '../hooks/useAppState';
import { SourceTag } from '../components/ui/SourceTag';
import { AllergyBanner } from '../components/ui/AllergyBanner';
import { Badge } from '../components/ui/Badge';
import { TrustBadge } from '../components/medicine/TrustBadge';
import { MarketOutlierFlag } from '../components/medicine/MarketOutlierFlag';
import { InteractionSummary } from '../components/medicine/InteractionSummary';
import { IcmrGuidelineCard } from './index';
import { useTranslation } from '../lib/i18n';
import './TransparencyCard.css';

// Sub-component for animating expandable symptom context
const SymptomContextSection = ({ context, symptoms }) => {
  const [isOpen, setIsOpen] = useState(false);
  const contentRef = useRef(null);
  const { t } = useTranslation();

  const toggle = (e) => {
    e.stopPropagation();
    if (!isOpen) {
      setIsOpen(true);
      setTimeout(() => {
        gsap.fromTo(contentRef.current,
          { height: 0, opacity: 0 },
          { height: 'auto', opacity: 1, duration: 0.35, ease: 'power2.out' }
        );
      }, 0);
    } else {
      gsap.to(contentRef.current, {
        height: 0,
        opacity: 0,
        duration: 0.3,
        ease: 'power2.in',
        onComplete: () => setIsOpen(false)
      });
    }
  };

  return (
    <div className="symptom-context-box" style={{ marginTop: 12 }}>
      <div className="symptom-text" style={{ fontSize: '0.875rem', fontWeight: 500, color: 'var(--color-text-main)' }}>{context}</div>
      <button 
        className="symptom-what-btn"
        onClick={toggle}
        style={{
          background: 'none',
          border: 'none',
          color: 'var(--color-primary)',
          fontSize: '0.8rem',
          fontWeight: 700,
          cursor: 'pointer',
          padding: '4px 0',
          marginTop: 4,
          display: 'inline-flex',
          alignItems: 'center',
          gap: 4
        }}
      >
        {t('card.whatDoesThisMean')} {isOpen ? '▲' : '▼'}
      </button>
      
      {isOpen && (
        <div 
          ref={contentRef} 
          className="symptom-disclaimer" 
          style={{ 
            fontSize: '0.825rem', 
            color: 'var(--color-text-muted)', 
            marginTop: 8, 
            lineHeight: 1.45, 
            padding: 12, 
            background: 'var(--color-surface-2)', 
            borderRadius: 8,
            overflow: 'hidden'
          }}
        >
          {t('card.symptomContextLine1')}{symptoms.join(' and ') || t('card.symptomContextFallback')}.
          <br /><br />
          {t('card.symptomContextLine2')}
          <br /><br />
          {t('card.symptomContextLine3')}
        </div>
      )}
    </div>
  );
};

export const TransparencyCard = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { setHistory, setSchedule } = useAppState();
  const { t } = useTranslation();

  const [expandedMeds, setExpandedMeds] = useState({});
  const [displaySavings, setDisplaySavings] = useState(0);
  // ICMR-NIN co-prescription guidelines state
  const [icmrGuidelines, setIcmrGuidelines] = useState([]);
  const [icmrLoading, setIcmrLoading] = useState(false);

  const isFromHistory = !!location.state?.prescriptionData;
  
  const interactionCheck = isFromHistory
    ? location.state.prescriptionData.interaction_check
    : (location.state?.interactionCheck || null);
  
  const symptoms = isFromHistory 
    ? (location.state.prescriptionData.symptoms ? location.state.prescriptionData.symptoms.split(', ') : [])
    : (location.state?.symptoms || []);
    
  const rawResults = isFromHistory
    ? location.state.prescriptionData.medicines 
    : (location.state?.resolvedResults || []);  

  const date = isFromHistory && location.state.prescriptionData.date
    ? new Date(location.state.prescriptionData.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })
    : new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });

  let totalSavings = 0;
  let brandedTotal = 0;
  let genericTotal = 0;

  const mapBackendResultToMed = (r, i) => {
    const duration = r.duration_days || 5;
    
    let mBranded = 0;
    let mGeneric = 0;
    let mSavings = 0;

    if (r.cost_projection?.projection_available && r.cost_projection.course) {
      mBranded = r.cost_projection.course.branded;
      mGeneric = r.cost_projection.course.generic;
      mSavings = r.cost_projection.course.saving || Math.max(0, mBranded - mGeneric);
    } else {
      // Fallback per-medicine cost calculation
      const brandedPricePerStrip = r.branded_price_per_strip || r.nppa?.ceiling_price_per_strip || 120;
      const genericPricePerStrip = r.jan_aushadhi?.mrp_per_strip || 40;
      
      mBranded = Math.floor(brandedPricePerStrip * (duration / 5));
      mGeneric = Math.floor(genericPricePerStrip * (duration / 5));
      mSavings = Math.max(0, mBranded - mGeneric);
    }

    brandedTotal += mBranded;
    genericTotal += mGeneric;
    totalSavings += mSavings;
    
    const consensusData = location.state?.ocrConsensusMap?.[r.input_name];
    
    return {
      id: i,
      inputName: r.input_name,
      dosage: r.dosage || '',
      frequency: r.frequency || '1 dose',
      duration_days: duration,
      composition: r.composition?.map(c => `${c.salt} ${c.strength}`).join(' + ') || (r.input_name ? `Composition for ${r.input_name} not in public database` : t('card.unknownComposition')),
      compositionSource: r.brand_match?.found ? { name: r.brand_match.source, date: r.brand_match.data_version } : { name: t('card.compositionSourceCdsco'), date: t('card.compositionSourceDate') },
      brandedPrice: r.branded_price_per_strip || r.nppa?.ceiling_price_per_strip || 0,
      genericPrice: r.jan_aushadhi?.mrp_per_strip || 0,
      priceSource: r.nppa?.found ? { name: r.nppa.source, date: r.nppa.effective_date || '' } : { name: t('card.sourcePmbjp'), date: t('card.priceSourceDate') },
      kendra: r.nearest_kendra ? { name: r.nearest_kendra.name, distance: `${r.nearest_kendra.distance_km} km` } : null,
      symptomContext: r.symptom_frequency?.context_note || (t('card.symptomContextPattern') + (symptoms.join(', ') || t('card.symptomContextPatternFallback')) + '.'),
      hasAllergyOverlap: r.allergy_alerts && r.allergy_alerts.length > 0,
      allergyInfo: r.allergy_alerts && r.allergy_alerts.length > 0 ? r.allergy_alerts[0].alert_message : '',
      compositionName: r.composition && r.composition.length > 0 ? r.composition[0].salt : (r.allergy_alerts?.[0]?.composition || "Amoxicillin"),
      declaredSensitivity: r.allergy_alerts?.[0]?.declared_sensitivity || "Penicillin sensitivity",
      isMatched: r.brand_match_found,
      savings: mSavings,
      // Dual-OCR consensus state (passed from CorrectionScreen via ocrConsensusMap)
      consensusState: consensusData?.resolution_state || null,
      rawGroq: consensusData?.raw_groq || null,
      rawQwen: consensusData?.raw_qwen || null,
      disagreementNote: consensusData?.disagreement_note || null,
      trust_badge: r.trust_badge || null,
      market_context: r.market_context || null
    };
  };

  const medicines = isFromHistory 
    ? rawResults 
    : rawResults.map(mapBackendResultToMed);

  if (isFromHistory) {
    totalSavings = location.state.prescriptionData.savings || 0;
    medicines.forEach(m => {
      brandedTotal += m.brandedPrice || 120;
      genericTotal += m.genericPrice || 40;
    });
  }

  // Ensure default stats display nicely
  if (brandedTotal === 0) {
    brandedTotal = medicines.reduce((acc, m) => acc + (m.brandedPrice || 120), 0);
  }
  if (genericTotal === 0) {
    genericTotal = medicines.reduce((acc, m) => acc + (m.genericPrice || 40), 0);
  }

  // Save to history automatically if this is a new scan
  useEffect(() => {
    const saveToHistory = async () => {
      if (isFromHistory || medicines.length === 0) return;
      
      const record = {
        id: Date.now().toString(),
        date: new Date().toISOString(),
        symptoms: symptoms.join(', '),
        medicines: medicines,
        savings: totalSavings,
        interaction_check: interactionCheck
      };
      
      await db.addHistoryRecord(record);
      const newHistory = await db.getHistory();
      setHistory(newHistory);
      
      const newScheduleEntries = medicines.map((m, i) => ({
        id: `med-${Date.now()}-${i}`,
        prescriptionId: record.id,
        medicine_name: m.inputName,
        dosage: m.dosage || '1 dose',
        time_of_day: m.frequency?.toLowerCase().includes('bd') || m.frequency?.toLowerCase().includes('night') ? 'evening' : 'morning',
        food_instruction: 'After meal',
        start_date: new Date().toISOString().split('T')[0],
        end_date: new Date(Date.now() + (m.duration_days || 5) * 24 * 60 * 60 * 1000).toISOString().split('T')[0]
      }));
      
      const currentSchedule = await db.getSchedule();
      const updatedSchedule = [...currentSchedule, ...newScheduleEntries];
      await db.saveSchedule(updatedSchedule);
      setSchedule(updatedSchedule);
    };
    
    saveToHistory();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Fetch ICMR-NIN guidelines in parallel when rawResults are available
  // Only for new scans (not history view). Fails silently — never affects rest of card.
  useEffect(() => {
    if (isFromHistory || !rawResults || rawResults.length === 0) return;

    // Extract active ingredient (salt) names from composition — NOT raw brand names.
    // rawResults[i].composition is an array of {salt, strength} objects from the backend.
    // Using .salt here because the ICMR keyword index is built on active ingredient names.
    const activeIngredients = [];
    rawResults.forEach(r => {
      if (r.composition && Array.isArray(r.composition)) {
        r.composition.forEach(c => {
          if (c.salt) activeIngredients.push(c.salt);
        });
      } else if (r.input_name) {
        // Fallback: use input_name if composition is unavailable
        activeIngredients.push(r.input_name);
      }
    });

    if (activeIngredients.length === 0) return;

    setIcmrLoading(true);
    api.getIcmrGuidelines(activeIngredients)
      .then(response => {
        if (response?.guidelines) {
          setIcmrGuidelines(response.guidelines);
        }
      })
      .catch(err => {
        // Fail silently — a broken ICMR call must never affect the rest of the card
        console.warn('[ICMR] Guideline fetch failed (non-fatal):', err?.message);
      })
      .finally(() => {
        setIcmrLoading(false);
      });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // GSAP Count-up animation for savings
  useEffect(() => {
    const obj = { val: 0 };
    gsap.to(obj, {
      val: totalSavings,
      duration: 1.2,
      ease: 'power2.out',
      onUpdate: () => {
        setDisplaySavings(Math.floor(obj.val));
      }
    });
  }, [totalSavings]);

  // GSAP stagger card reveal
  useEffect(() => {
    gsap.fromTo('.med-detail-card',
      { opacity: 0, y: 15 },
      { opacity: 1, y: 0, duration: 0.5, stagger: 0.1, ease: 'power2.out', delay: 0.2 }
    );
  }, [medicines]);

  const handleDownloadPdf = async () => {
    try {
      const pdfData = await api.downloadCardPdf({ medicines, symptoms, savings: totalSavings, date }, [], Date.now().toString());
      const pdfBlob = new Blob([pdfData], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(pdfBlob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `PrescriptIQ_Card_${date}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert(t('card.downloadError') + err.message);
    }
  };

  const handleShareImage = async () => {
    try {
      const imageData = await api.downloadCardImage({ medicines, symptoms, savings: totalSavings, date }, [], Date.now().toString());
      const imageBlob = new Blob([imageData], { type: 'image/png' });
      const file = new File([imageBlob], `PrescriptIQ_Card_${date}.png`, { type: 'image/png' });
      if (navigator.share && navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({
          files: [file],
          title: t('card.shareTitle'),
          text: t('card.shareText'),
        });
      } else {
        const url = window.URL.createObjectURL(imageBlob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `PrescriptIQ_Card_${date}.png`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
      }
    } catch (err) {
      alert(t('card.shareError') + err.message);
    }
  };

  const duration = useMemo(() => {
    if (isFromHistory && location.state?.prescriptionData?.duration) {
      return location.state.prescriptionData.duration;
    }
    if (rawResults && rawResults.length > 0) {
      return Math.max(...rawResults.map(r => r.duration_days || r.duration || 5));
    }
    return 7;
  }, [isFromHistory, location.state?.prescriptionData, rawResults]);

  const getAdherenceDots = (days) => {
    const dots = [];
    for (let d = 0; d < days; d++) {
      if (d === days - 2) {
        dots.push('amber');
      } else if (d % 3 === 0 && d !== 0) {
        dots.push('grey');
      } else {
        dots.push('teal');
      }
    }
    return dots;
  };

  const toggleExpand = (id) => {
    setExpandedMeds(prev => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="transparency-card-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label={t('common.backToHome')}>
          <ChevronLeft size={22} />
        </button>
        <div className="header-actions">
          <button className="icon-btn" onClick={handleShareImage} aria-label={t('card.shareAriaLabel')}><Share2 size={18} /></button>
          <button className="icon-btn" onClick={handleDownloadPdf} aria-label={t('card.downloadAriaLabel')}><Download size={18} /></button>
        </div>
      </div>

      <div className="card-document fade-in-up">
        <div className="doc-header">
          <div className="doc-meta">
            <span>{date}</span>
            <span className="dot-sep">•</span>
            <span>{t('card.medicinesCount', { count: medicines.length })}</span>
            {symptoms.length > 0 && (
              <>
                <span className="dot-sep">•</span>
                <span>{t('card.forSymptoms')}{symptoms.join(', ')}</span>
              </>
            )}
          </div>

          {/* Adherence Timeline Preview */}
          <div className="adherence-timeline-box" style={{ marginTop: 16 }}>
            <div className="adherence-timeline-label">
              {t('card.adherenceTimeline', { count: duration })}
            </div>
            <div className="adherence-timeline">
              {getAdherenceDots(duration).map((status, idx) => (
                <span 
                  key={idx} 
                  className={`adherence-dot adherence-dot--${status}`}
                  title={status === 'teal' ? t('common.doseTaken') : status === 'amber' ? t('common.refillAlert') : t('common.doseNotMarked')}
                />
              ))}
            </div>
          </div>
          
          <div className="savings-hero" style={{ marginBottom: 20 }}>
            <span className="savings-label">{t('card.youCouldSave')}</span>
            <h1 className="font-display savings-amount text-amber">₹{displaySavings.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</h1>
            <span className="savings-subtext">{t('card.acrossCourse')}</span>
          </div>

          {/* BENTO GRID: Stats summary block only */}
          <div className="summary-stats-bento">
            <div className="summary-stat-card">
              <span className="stat-label">{t('card.statBranded')}</span>
              <span className="stat-val">₹{brandedTotal}</span>
            </div>
            <div className="summary-stat-card text-primary" style={{ background: 'var(--color-primary-light)' }}>
              <span className="stat-label" style={{ color: 'var(--color-primary)' }}>{t('card.statGeneric')}</span>
              <span className="stat-val">₹{genericTotal}</span>
            </div>
            <div className="summary-stat-card text-amber" style={{ background: 'var(--color-amber-light)' }}>
              <span className="stat-label" style={{ color: 'var(--color-amber)' }}>{t('card.statSavings')}</span>
              <span className="stat-val">₹{totalSavings}</span>
            </div>
          </div>
        </div>

        <InteractionSummary interactionCheck={interactionCheck} />

        <div className="med-list">
          {medicines.map((med) => {
            const isExpanded = expandedMeds[med.id];
            const hasGeneric = med.genericPrice > 0;
            const hasBrandedPrice = med.brandedPrice > 0;

            return (
              <div key={med.id} className={`med-detail-card card ${isExpanded ? 'is-expanded' : ''}`} style={{ padding: 0 }}>
                {/* Per-Medicine Allergy Banner Check */}
                {med.hasAllergyOverlap && (
                  <div className="allergy-strip" style={{ padding: '12px 12px 0' }}>
                    <AllergyBanner composition={med.compositionName} sensitivity={med.declaredSensitivity} />
                  </div>
                )}
                
                <div className="med-header" onClick={() => toggleExpand(med.id)}>
                  <div className="med-title-area">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                      <h3 className="med-name">{med.inputName}</h3>
                      {med.consensusState && (
                        <Badge 
                          variant={
                            med.consensusState.startsWith('consensus') ? 'primary'
                            : med.consensusState === 'unresolved' ? 'alert'
                            : 'amber'
                          }
                          style={{ padding: '2px 8px', fontSize: '0.7rem', fontWeight: 600, gap: '4px' }}
                        >
                          {med.consensusState === 'consensus_verified' && <><CheckCircle2 size={12} /> {t('card.dualVerified', 'Dual-verified')}</>}
                          {med.consensusState === 'consensus_bridged' && <><CheckCircle2 size={12} /> {t('card.bridged', 'Bridged')}</>}
                          {med.consensusState === 'model_a_only' && <><Flag size={12} /> {t('card.groqOnly', 'Groq only')}</>}
                          {med.consensusState === 'model_b_only' && <><Flag size={12} /> {t('card.qwenOnly', 'Qwen only')}</>}
                          {med.consensusState === 'disagreement' && <><AlertTriangle size={12} /> {t('card.conflict', 'Conflict')}</>}
                          {med.consensusState === 'unresolved' && <><XCircle size={12} /> {t('card.unresolved', 'Unresolved')}</>}
                        </Badge>
                      )}
                    </div>
                    <p className="med-comp">{med.composition}</p>
                    {med.consensusState === 'disagreement' && med.disagreementNote && (
                      <p style={{ fontSize: '0.75rem', color: 'var(--color-alert)', marginTop: 4, fontWeight: 500 }}>
                        {med.disagreementNote}
                      </p>
                    )}
                  </div>
                  <button className="expand-btn">
                    {isExpanded ? <ChevronUp size={20} /> : <ChevronDown size={20} />}
                  </button>
                </div>

                {isExpanded && (
                  <div className="med-expanded-content">
                    <div className="comp-source-row">
                      <span className="text-muted text-sm" style={{ fontWeight: 500 }}>{t('card.compositionVerifiedVia')}</span>
                      <SourceTag source={med.compositionSource.name} date={med.compositionSource.date} />
                    </div>

                    <div className="price-comparison">
                      {hasBrandedPrice ? (
                        <div className="price-col branded">
                          <span className="price-label">{t('card.brandedStrip')}</span>
                          <span className="price-val">₹{med.brandedPrice.toFixed(2)}</span>
                          <SourceTag source={med.priceSource.name} date={med.priceSource.date} />
                          <MarketOutlierFlag marketContext={med.market_context} />
                        </div>
                      ) : (
                        /* DESIGNED MINIMUM STATE: No NPPA ceiling found */
                        <div className="price-col branded unmatched">
                          <span className="price-label">{t('card.brandedStrip')}</span>
                          <span className="price-val text-muted" style={{ fontSize: '0.9rem' }}>{t('card.marketPrice')}</span>
                          <span style={{ fontSize: '0.65rem', color: 'var(--color-text-light)', display: 'block', marginTop: 4 }}>
                            {t('card.noCeilingPrice')}
                          </span>
                        </div>
                      )}
                      
                      <div className="price-vs">{t('card.vs')}</div>
                      
                      {hasGeneric ? (
                        <div className="price-col generic">
                          <span className="price-label">{t('card.listedGeneric')}</span>
                          <span className="price-val text-primary">₹{med.genericPrice.toFixed(2)}</span>
                          <SourceTag source={t('card.sourcePmbjp')} date={t('card.priceSourceDate')} />
                          <TrustBadge trustBadge={med.trust_badge} />
                        </div>
                      ) : (
                        /* DESIGNED MINIMUM STATE: No generic equivalent found */
                        <div className="price-col generic unmatched">
                          <span className="price-label">{t('card.listedGeneric')}</span>
                          <span className="price-val text-muted" style={{ fontSize: '0.9rem' }}>{t('card.notAvailable')}</span>
                          <span style={{ fontSize: '0.65rem', color: 'var(--color-text-light)', display: 'block', marginTop: 4 }}>
                            {t('card.noJanAushadhi')}
                          </span>
                        </div>
                      )}
                    </div>

                    {hasGeneric && med.kendra ? (
                      <div className="kendra-info">
                        <MapPin size={18} color="var(--color-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <div className="kendra-name">{t('card.genericListedAt', { name: med.kendra.name })}</div>
                          <div className="kendra-dist">{t('card.kendraDistance', { distance: med.kendra.distance })}</div>
                        </div>
                      </div>
                    ) : (
                      <div className="kendra-info" style={{ background: 'var(--color-surface-2)' }}>
                        <MapPin size={18} color="var(--color-text-muted)" style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <div className="kendra-name text-muted">{t('card.noKendra')}</div>
                          <div className="kendra-dist">{t('card.askPharmacy', { composition: med.composition })}</div>
                        </div>
                      </div>
                    )}

                    {med.symptomContext && (
                      <SymptomContextSection context={med.symptomContext} symptoms={symptoms} />
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* ICMR-NIN Dietary & Lifestyle Guidance section */}
        {icmrLoading && (
          <div className="icmr-section" style={{ padding: '0 0 8px' }}>
            <div className="icmr-section__heading">Dietary &amp; Lifestyle Guidance</div>
            {/* Skeleton placeholders while loading */}
            {[0, 1].map(i => (
              <div
                key={i}
                style={{
                  height: 54,
                  background: 'var(--color-surface-2)',
                  borderRadius: 'var(--radius-card)',
                  marginBottom: 8,
                  animation: 'pulse 1.4s ease-in-out infinite'
                }}
              />
            ))}
          </div>
        )}

        {!icmrLoading && icmrGuidelines.length > 0 && (
          <div className="icmr-section">
            <div className="icmr-section__heading">Dietary &amp; Lifestyle Guidance</div>
            <div className="icmr-section__subheading">
              Based on ICMR-NIN 2024 recommendations for medicines in your prescription
            </div>
            <div className="icmr-section__cards">
              {icmrGuidelines.map((guideline, idx) => (
                <IcmrGuidelineCard key={`${guideline.drug_class}-${idx}`} guideline={guideline} />
              ))}
            </div>
          </div>
        )}

        <div className="disclaimer-footer">
          {t('card.disclaimer')}
        </div>
      </div>
      
      <div className="card-sticky-actions">
        <button className="btn btn-secondary" style={{ flex: 1 }} onClick={() => navigate('/cost')}>{t('card.viewCostBreakdown')}</button>
        <button className="btn btn-primary" style={{ flex: 1 }} onClick={() => navigate('/schedule')}>{t('card.scheduleDoses')}</button>
      </div>
    </div>
  );
};

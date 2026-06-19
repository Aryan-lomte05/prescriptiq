import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ChevronLeft, Share2, Download, MapPin, ChevronDown, ChevronUp } from 'lucide-react';
import { api } from '../lib/api';
import { db } from '../lib/db';
import { useAppState } from '../hooks/useAppState';
import { SourceTag } from '../components/ui/SourceTag';
import { AlertBanner } from '../components/ui/AlertBanner';
import { notifyFirstScanComplete } from '../lib/pwa';
import './TransparencyCard.css';

export const TransparencyCard = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { setHistory, setSchedule } = useAppState();

  const [expandedMeds, setExpandedMeds] = useState({});
  const [showSymptomInfo, setShowSymptomInfo] = useState(false);

  // We could be arriving here from CorrectionScreen (new scan)
  // or HistoryScreen (viewing past scan)
  const isFromHistory = !!location.state?.prescriptionData;
  
  const symptoms = isFromHistory 
    ? (location.state.prescriptionData.symptoms ? location.state.prescriptionData.symptoms.split(', ') : [])
    : (location.state?.symptoms || []);
    
  const rawResults = isFromHistory
    ? location.state.prescriptionData.medicines // from history format
    : (location.state?.resolvedResults || []);  // from backend response

  const date = isFromHistory && location.state.prescriptionData.date
    ? new Date(location.state.prescriptionData.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })
    : new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });

  let totalSavings = 0;

  const mapBackendResultToMed = (r, i) => {
    let savings = 0;
    if (r.cost_projection?.projection_available && r.cost_projection?.course?.generic_savings) {
      savings = r.cost_projection.course.generic_savings;
    }
    totalSavings += savings;
    
    return {
      id: i,
      inputName: r.input_name,
      dosage: r.dosage || '',
      frequency: r.frequency || '1 dose',
      duration_days: r.duration_days || 5,
      composition: r.composition?.map(c => `${c.salt} ${c.strength}`).join(' + ') || 'Unknown Composition',
      compositionSource: r.brand_match?.found ? { name: r.brand_match.source, date: r.brand_match.data_version } : { name: 'Unknown', date: '' },
      brandedPrice: r.branded_price_per_strip || 0,
      genericPrice: r.jan_aushadhi?.mrp_per_strip || 0,
      priceSource: r.nppa?.found ? { name: r.nppa.source, date: r.nppa.effective_date || '' } : { name: 'PMBJP', date: '' },
      kendra: r.nearest_kendra ? { name: r.nearest_kendra.name, distance: `${r.nearest_kendra.distance_km} km` } : null,
      symptomContext: r.symptom_frequency?.context_note || null,
      hasAllergyOverlap: r.allergy_alerts && r.allergy_alerts.length > 0,
      allergyInfo: r.allergy_alerts && r.allergy_alerts.length > 0 ? r.allergy_alerts[0].alert_message : '',
      isMatched: r.brand_match_found,
      savings
    };
  };

  const medicines = isFromHistory 
    ? rawResults // already mapped when saved to history
    : rawResults.map(mapBackendResultToMed);

  if (isFromHistory) {
    totalSavings = location.state.prescriptionData.savings || 0;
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
        savings: totalSavings
      };
      
      await db.addHistoryRecord(record);
      const newHistory = await db.getHistory();
      setHistory(newHistory);
      
      // Auto-schedule (in a real app, this would be an explicit user action)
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

      // Trigger install banner + notification permission after first scan
      notifyFirstScanComplete();
    };
    
    saveToHistory();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleDownloadPdf = async () => {
    try {
      const blob = await api.downloadCardPdf({ medicines, symptoms, savings: totalSavings, date }, [], Date.now().toString());
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `PrescriptIQ-Card-${Date.now()}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert("Failed to download PDF: " + err.message);
    }
  };

  const handleShareImage = async () => {
    try {
      const blob = await api.downloadCardImage({ medicines, symptoms, savings: totalSavings, date }, [], Date.now().toString());
      const file = new File([blob], 'prescriptiq-card.png', { type: 'image/png' });
      if (navigator.share && navigator.canShare && navigator.canShare({ files: [file] })) {
        await navigator.share({
          files: [file],
          title: 'My PrescriptIQ Card',
          text: 'Check out my prescription transparency card!',
        });
      } else {
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `PrescriptIQ-Card-${Date.now()}.png`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
      }
    } catch (err) {
      alert("Failed to share image: " + err.message);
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
        <button className="back-btn" onClick={() => navigate('/home')}>
          <ChevronLeft size={22} />
        </button>
        <div className="header-actions">
          <button className="icon-btn" onClick={handleShareImage}><Share2 size={18} /></button>
          <button className="icon-btn" onClick={handleDownloadPdf}><Download size={18} /></button>
        </div>
      </div>

      <div className="card-document fade-in-up">
        <div className="doc-header">
          <div className="doc-meta">
            <span>{date}</span>
            <span className="dot-sep">•</span>
            <span>{medicines.length} Medicines</span>
            {symptoms.length > 0 && (
              <>
                <span className="dot-sep">•</span>
                <span>For: {symptoms.join(', ')}</span>
              </>
            )}
          </div>

          {/* Adherence Timeline Preview */}
          <div className="adherence-timeline-box" style={{ marginTop: 16 }}>
            <div className="adherence-timeline-label">
              Adherence Timeline ({duration} Days)
            </div>
            <div className="adherence-timeline">
              {getAdherenceDots(duration).map((status, idx) => (
                <span 
                  key={idx} 
                  className={`adherence-dot adherence-dot--${status}`}
                  title={status === 'teal' ? 'Dose marked taken' : status === 'amber' ? 'Refill reminder alert' : 'Dose not marked'}
                />
              ))}
            </div>
          </div>
          
          <div className="savings-hero" style={{ marginBottom: 20 }}>
            <span className="savings-label">You could save up to</span>
            <h1 className="font-display savings-amount text-amber">₹{totalSavings.toLocaleString('en-IN', { maximumFractionDigits: 0 })}</h1>
            <span className="savings-subtext">across a typical course</span>
          </div>
        </div>

        <div className="med-list">
          {medicines.map((med, idx) => {
            const isExpanded = expandedMeds[med.id];
            return (
              <div key={med.id} className={`med-detail-card card ${isExpanded ? 'is-expanded' : ''}`} style={{ padding: 0, animationDelay: `${idx * 0.1}s` }}>
                {med.hasAllergyOverlap && (
                  <div className="allergy-strip">
                    <AlertBanner type="amber">
                      {med.allergyInfo}
                    </AlertBanner>
                  </div>
                )}
                
                <div className="med-header" onClick={() => toggleExpand(med.id)}>
                  <div className="med-title-area">
                    <h3 className="med-name">{med.inputName}</h3>
                    <p className="med-comp">{med.composition}</p>
                  </div>
                  <button className="expand-btn">
                    {isExpanded ? <ChevronUp size={20} /> : <ChevronDown size={20} />}
                  </button>
                </div>

                {isExpanded && (
                  <div className="med-expanded-content">
                    <div className="comp-source-row">
                      <span className="text-muted text-sm" style={{ fontWeight: 500 }}>Composition verified via</span>
                      <SourceTag source={med.compositionSource.name} date={med.compositionSource.date} />
                    </div>

                    <div className="price-comparison">
                      <div className="price-col branded">
                        <span className="price-label">Branded Strip</span>
                        <span className="price-val">₹{med.brandedPrice.toFixed(2)}</span>
                        <SourceTag source={med.priceSource.name} date={med.priceSource.date} />
                      </div>
                      <div className="price-vs">vs</div>
                      <div className="price-col generic">
                        <span className="price-label">Listed Generic</span>
                        <span className="price-val text-primary">₹{med.genericPrice.toFixed(2)}</span>
                        <SourceTag source="PMBJP" />
                      </div>
                    </div>

                    {med.kendra ? (
                      <div className="kendra-info">
                        <MapPin size={18} color="var(--color-primary)" style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <div className="kendra-name">Generic listed at {med.kendra.name}</div>
                          <div className="kendra-dist">{med.kendra.distance} away</div>
                        </div>
                      </div>
                    ) : (
                      <div className="kendra-info" style={{ background: 'var(--color-surface-2)' }}>
                        <MapPin size={18} color="var(--color-text-muted)" style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <div className="kendra-name text-muted">No generic kendra nearby</div>
                          <div className="kendra-dist">Consider asking your local pharmacy</div>
                        </div>
                      </div>
                    )}

                    {med.symptomContext && (
                      <div className="symptom-context-box">
                        <div className="symptom-text">{med.symptomContext}</div>
                        <button 
                          className="symptom-what-btn"
                          onClick={(e) => { e.stopPropagation(); setShowSymptomInfo(!showSymptomInfo); }}
                        >
                          What does this mean?
                        </button>
                        
                        {showSymptomInfo && (
                          <div className="symptom-disclaimer">
                            Based on publicly available prescribing data, this medicine is commonly documented for the noted symptoms. Prescribing decisions depend on examination findings, test results, and your full medical history — information only your doctor has. If you have questions, ask your pharmacist or note it for your next visit.
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="disclaimer-footer">
          PrescriptIQ presents publicly available information from NPPA, PMBJP, and published healthcare literature. It does not provide diagnosis, clinical recommendations, or medicine substitution guidance. Always consult a licensed medical practitioner for healthcare decisions.
        </div>
      </div>
      
      <div className="card-sticky-actions">
        <button className="btn btn-secondary" style={{ flex: 1 }} onClick={() => navigate('/cost')}>Cost Breakdown</button>
        <button className="btn btn-primary" style={{ flex: 1 }} onClick={() => navigate('/schedule')}>Schedule Doses</button>
      </div>
    </div>
  );
};

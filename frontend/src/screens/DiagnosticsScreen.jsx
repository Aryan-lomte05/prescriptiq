import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, Search, Info } from 'lucide-react';
import { api } from '../lib/api';
import { SourceTag } from '../components/ui/SourceTag';
import { Skeleton } from '../components/ui/Skeleton';
import { useTranslation } from '../lib/i18n';
import './DiagnosticsScreen.css';

export const DiagnosticsScreen = () => {
  const navigate = useNavigate();
  const { t } = useTranslation();
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [error, setError] = useState('');
  const debounceTimer = useRef(null);

  const fetchDiagnostics = async (searchQuery) => {
    const trimmed = searchQuery.trim();
    if (!trimmed) {
      setResults([]);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const tests = trimmed.split(',').map(t => t.trim()).filter(Boolean);
      const response = await api.lookupDiagnostics(tests);
      setResults(response.results || []);
    } catch (err) {
      console.error(err);
      setError(t('diagnostics.searchError'));
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (debounceTimer.current) clearTimeout(debounceTimer.current);

    debounceTimer.current = setTimeout(() => {
      fetchDiagnostics(query);
    }, 300);

    return () => {
      if (debounceTimer.current) clearTimeout(debounceTimer.current);
    };
  }, [query]);

  return (
    <div className="transparency-card-screen diagnostics-screen">
      <div className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label={t('diagnostics.backBtnAria')}>
          <ChevronLeft size={22} />
        </button>
        <h2 className="font-display" style={{ fontSize: '1.25rem', margin: 0 }}>{t('diagnostics.title')}</h2>
        <div style={{ width: 40 }} />
      </div>

      <div style={{ padding: '16px 20px' }}>
        <div className="search-box-container" style={{ position: 'relative', marginBottom: 20 }}>
          <input
            type="text"
            className="search-input"
            placeholder={t('diagnostics.placeholderSearch')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            style={{
              width: '100%',
              padding: '12px 16px 12px 42px',
              borderRadius: '12px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text-main)',
              fontSize: '0.95rem',
              outline: 'none',
              transition: 'border-color var(--transition-base)',
            }}
          />
          <Search
            size={18}
            color="var(--color-text-muted)"
            style={{
              position: 'absolute',
              left: 14,
              top: '50%',
              transform: 'translateY(-50%)',
            }}
          />
        </div>

        {loading && (
          <div className="loading-state" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Skeleton height="80px" style={{ borderRadius: 12 }} />
            <Skeleton height="80px" style={{ borderRadius: 12 }} />
          </div>
        )}

        {!loading && error && (
          <div 
            className="error-state card" 
            style={{ 
              padding: 20, 
              textAlign: 'center', 
              border: '1px solid var(--color-alert)', 
              background: 'var(--color-alert-light)',
              borderRadius: 12,
              color: 'var(--color-alert)'
            }}
          >
            <p style={{ margin: 0, fontWeight: 600 }}>{error}</p>
          </div>
        )}

        {!loading && !error && query.trim() && results.length === 0 && (
          <div className="empty-state card" style={{ padding: 30, textAlign: 'center', color: 'var(--color-text-muted)' }}>
            <p style={{ margin: 0, fontWeight: 500 }}>{t('diagnostics.emptyNoRates', { query })}</p>
          </div>
        )}

        {!loading && !error && !query.trim() && (
          <div className="empty-state card" style={{ padding: 40, textAlign: 'center', color: 'var(--color-text-muted)' }}>
            <Info size={32} style={{ margin: '0 auto 12px', color: 'var(--color-primary)', opacity: 0.8 }} />
            <p style={{ margin: 0, fontWeight: 500, fontSize: '0.9rem', lineHeight: 1.5 }}>
              {t('diagnostics.emptyInitial')}
            </p>
          </div>
        )}

        {!loading && !error && results.length > 0 && (
          <div className="med-list diagnostics-list" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {results.map((result, idx) => (
              <div 
                key={idx} 
                className="med-detail-card card" 
                style={{ 
                  padding: 16, 
                  display: 'flex', 
                  flexDirection: 'column', 
                  gap: 10,
                  border: '1px solid var(--color-border)',
                  background: 'var(--color-surface)',
                  borderRadius: 12
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <div>
                    <h3 className="med-name" style={{ fontSize: '1rem', fontWeight: 700, margin: 0 }}>
                      {result.canonical_name || result.input_name}
                    </h3>
                    {result.category && (
                      <span className="badge" style={{ marginTop: 6, display: 'inline-block', fontSize: '0.7rem', padding: '2px 8px', borderRadius: 4, background: 'var(--color-surface-2)', color: 'var(--color-text-muted)' }}>
                        {result.category}
                      </span>
                    )}
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <span style={{ fontSize: '0.75rem', color: 'var(--color-text-light)', display: 'block', textTransform: 'uppercase', fontWeight: 600 }}>
                      {t('diagnostics.cghsRateLabel')}
                    </span>
                    <span className="price-val text-primary" style={{ fontSize: '1.2rem', fontWeight: 800, color: 'var(--color-primary)' }}>
                      {result.found && result.cghs_ceiling_rate !== null ? `₹${result.cghs_ceiling_rate}` : t('diagnostics.na')}
                    </span>
                  </div>
                </div>

                {!result.found && result.not_found_reason && (
                  <p style={{ fontSize: '0.8rem', color: 'var(--color-alert)', margin: 0 }}>
                    {result.not_found_reason}
                  </p>
                )}

                <div 
                  className="comp-source-row" 
                  style={{ 
                    display: 'flex', 
                    justifyContent: 'space-between', 
                    alignItems: 'center', 
                    borderTop: '1px solid var(--color-border)', 
                    paddingTop: 8,
                    fontSize: '0.75rem'
                  }}
                >
                  <span className="text-muted" style={{ fontSize: '0.75rem', color: 'var(--color-text-light)' }}>
                    {t('diagnostics.benchmarkSourced')}
                  </span>
                  <SourceTag source={result.source} date="2023-24" />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

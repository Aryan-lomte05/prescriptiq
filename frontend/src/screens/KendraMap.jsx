import React, { useState, useEffect, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { ChevronLeft, MapPin, Navigation, Compass, ArrowRight, ExternalLink } from 'lucide-react';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import L from 'leaflet';
import { calculateDistance } from '../lib/kendra/distance';
import { Skeleton } from '../components/ui/Skeleton';
import 'leaflet/dist/leaflet.css';
import './KendraMap.css';

// React-Leaflet helper to pan map to dynamic coordinates
function ChangeMapView({ center }) {
  const map = useMap();
  useEffect(() => {
    if (center) {
      map.setView([center.lat, center.lng], 13, { animate: true, duration: 0.8 });
    }
  }, [center, map]);
  return null;
}

export const KendraMap = () => {
  const navigate = useNavigate();

  // State
  const [allKendras, setAllKendras] = useState([]);
  const [filteredKendras, setFilteredKendras] = useState([]);
  const [selectedKendra, setSelectedKendra] = useState(null);
  const [userCoords, setUserCoords] = useState(null); // { lat, lng }
  const [mapCenter, setMapCenter] = useState(null);   // { lat, lng }
  
  const [pincode, setPincode] = useState('');
  const [searchPincode, setSearchPincode] = useState('');
  const [locationStatus, setLocationStatus] = useState('acquiring'); // 'acquiring' | 'success' | 'pincode' | 'empty'
  const [loading, setLoading] = useState(true);
  const [showAll, setShowAll] = useState(false);

  // Load kendra data from json file
  const loadKendraData = async (coords, pincodeVal) => {
    setLoading(true);
    try {
      const res = await fetch('/data/kendra-locations.json');
      if (!res.ok) {
        throw new Error(`Failed to load locations: ${res.status}`);
      }
      const data = await res.json();
      const list = data.kendra_locations || [];
      setAllKendras(list);

      if (coords) {
        // Calculate distances and sort
        const sorted = list.map(k => {
          const dist = calculateDistance(coords.lat, coords.lng, k.lat, k.lng);
          return { ...k, distance: dist };
        }).sort((a, b) => a.distance - b.distance);

        setFilteredKendras(sorted);
        if (sorted.length > 0) {
          setSelectedKendra(sorted[0]);
          setMapCenter({ lat: coords.lat, lng: coords.lng });
          setLocationStatus('success');
        } else {
          setLocationStatus('empty');
        }
      } else if (pincodeVal) {
        // Filter by exact match or first 3 digits
        const matched = list.filter(k => {
          return k.pincode === pincodeVal || k.pincode.substring(0, 3) === pincodeVal.substring(0, 3);
        });

        if (matched.length === 0) {
          setFilteredKendras([]);
          setLocationStatus('empty');
        } else {
          // Average coordinates of matching kendras to find approximate center
          const hasCoords = matched.filter(k => k.lat && k.lng);
          if (hasCoords.length > 0) {
            const sumLat = hasCoords.reduce((sum, k) => sum + k.lat, 0);
            const sumLng = hasCoords.reduce((sum, k) => sum + k.lng, 0);
            const centerLat = sumLat / hasCoords.length;
            const centerLng = sumLng / hasCoords.length;

            const sorted = matched.map(k => {
              const dist = calculateDistance(centerLat, centerLng, k.lat, k.lng);
              return { ...k, distance: dist };
            }).sort((a, b) => a.distance - b.distance);

            setFilteredKendras(sorted);
            setSelectedKendra(sorted[0]);
            setMapCenter({ lat: centerLat, lng: centerLng });
            setLocationStatus('success');
          } else {
            // Fallback if no coordinates available
            const sorted = matched.map(k => ({ ...k, distance: null }));
            setFilteredKendras(sorted);
            setSelectedKendra(sorted[0]);
            setLocationStatus('success');
          }
        }
      }
    } catch (err) {
      console.error("Error loading kendra locations:", err);
      setLocationStatus('pincode');
    } finally {
      setLoading(false);
    }
  };

  // Attempt silent geolocation on mount
  useEffect(() => {
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (position) => {
          const lat = position.coords.latitude;
          const lng = position.coords.longitude;
          setUserCoords({ lat, lng });
          loadKendraData({ lat, lng }, null);
        },
        (error) => {
          // Denied/failed silently: fall back to pincode
          setLocationStatus('pincode');
          setLoading(false);
        },
        { enableHighAccuracy: true, timeout: 5000, maximumAge: 0 }
      );
    } else {
      setLocationStatus('pincode');
      setLoading(false);
    }
  }, []);

  const handlePincodeSubmit = (e) => {
    e.preventDefault();
    const cleanPin = pincode.trim();
    if (cleanPin.length < 3) return;
    setSearchPincode(cleanPin);
    setUserCoords(null); // Clear GPS coordinates since we are using pincode
    loadKendraData(null, cleanPin);
  };

  // Split matches for rail
  const railKendras = useMemo(() => {
    return filteredKendras.slice(0, 5);
  }, [filteredKendras]);

  const hasMoreMatches = filteredKendras.length > 5;

  const handleSelectKendra = (k) => {
    setSelectedKendra(k);
    if (k.lat && k.lng) {
      setMapCenter({ lat: k.lat, lng: k.lng });
    }
  };

  return (
    <div className={`kendra-screen ${showAll ? 'layout-expanded' : ''}`}>
      {/* Header */}
      <header className="screen-header">
        <button className="back-btn" onClick={() => navigate('/home')} aria-label="Go back">
          <ChevronLeft size={20} />
        </button>
        <h1 className="screen-title font-display text-xl">Jan Aushadhi Kendras</h1>
        <div style={{ width: 40 }} />
      </header>

      <div className="kendra-content">
        {/* Location chip / Pincode entry */}
        <div className="location-control-section">
          {locationStatus === 'acquiring' && (
            <div className="location-acquiring-chip">
              <Compass size={14} className="spinning-icon" />
              <span>Locating Jan Aushadhi Kendras...</span>
            </div>
          )}

          {locationStatus === 'success' && userCoords && (
            <div className="location-teal-chip">
              <MapPin size={14} className="pulse-icon" />
              <span>Using your current location</span>
            </div>
          )}

          {(locationStatus === 'pincode' || (locationStatus === 'success' && !userCoords) || locationStatus === 'empty') && (
            <div className="pincode-entry-box">
              <label className="pincode-label">
                Enter your pincode to find nearby Jan Aushadhi Kendras.
              </label>
              <form onSubmit={handlePincodeSubmit} className="pincode-form">
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={pincode}
                  onChange={(e) => setPincode(e.target.value.replace(/\D/g, ''))}
                  placeholder="e.g. 400028"
                  className="pincode-input"
                  aria-label="Pincode"
                />
                <button type="submit" className="pincode-submit-btn font-semibold" disabled={pincode.length < 3}>
                  Find Kendras
                </button>
              </form>
            </div>
          )}
        </div>

        {/* Loading state - Skeletons */}
        {loading && (
          <div className="kendra-loading-container">
            {/* Skeleton Rail */}
            <div className="rail-skeleton-container">
              <Skeleton width="180px" height="94px" borderRadius="16px" />
              <Skeleton width="180px" height="94px" borderRadius="16px" />
              <Skeleton width="180px" height="94px" borderRadius="16px" />
            </div>
            {/* Skeleton Map */}
            <Skeleton height="60%" className="map-skeleton-box mt-4" borderRadius="16px" />
          </div>
        )}

        {/* Empty state */}
        {!loading && locationStatus === 'empty' && (
          <div className="kendra-empty-state font-body">
            <div className="empty-icon-wrap">
              <MapPin size={48} color="var(--color-text-light)" />
            </div>
            <h3 className="empty-title font-semibold text-lg">No Kendras Found</h3>
            <p className="empty-desc text-sm">
              No Jan Aushadhi Kendras found in this area. Try a nearby pincode.
            </p>
            <form onSubmit={handlePincodeSubmit} className="empty-correction-form mt-4">
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={pincode}
                onChange={(e) => setPincode(e.target.value.replace(/\D/g, ''))}
                placeholder="Enter nearby pincode"
                className="pincode-input"
              />
              <button type="submit" className="pincode-submit-btn" disabled={pincode.length < 3}>
                Search
              </button>
            </form>
          </div>
        )}

        {/* Success View */}
        {!loading && locationStatus === 'success' && (
          <div className="kendra-view-layout">
            
            {/* Rail view: only if not in showAll mode */}
            {!showAll && (
              <div className="kendra-horizontal-rail" role="tablist" aria-label="Nearby Kendras">
                {railKendras.map((k) => {
                  const isSelected = selectedKendra?.kendra_id === k.kendra_id;
                  return (
                    <div
                      key={k.kendra_id}
                      className={`kendra-rail-card ${isSelected ? 'is-selected' : ''}`}
                      onClick={() => handleSelectKendra(k)}
                      role="tab"
                      aria-selected={isSelected}
                    >
                      <h4 className="card-kendra-name font-semibold">{k.name.replace("Jan Aushadhi Kendra - ", "")}</h4>
                      <div className="card-meta">
                        {k.distance !== null && (
                          <span className="card-distance font-bold text-primary">{k.distance.toFixed(1)} km</span>
                        )}
                        <span className="card-district">{k.district}</span>
                      </div>
                    </div>
                  );
                })}

                {hasMoreMatches && (
                  <div className="kendra-rail-card show-all-card" onClick={() => setShowAll(true)}>
                    <span className="show-all-label font-bold text-primary">Show all</span>
                    <span className="show-all-count text-xs">{filteredKendras.length} locations</span>
                    <ArrowRight size={16} className="show-all-arrow" />
                  </div>
                )}
              </div>
            )}

            {/* Map Container */}
            <div className="kendra-map-wrapper">
              {mapCenter && (
                <MapContainer
                  center={[mapCenter.lat, mapCenter.lng]}
                  zoom={13}
                  scrollWheelZoom={true}
                  className="leaflet-kendra-map"
                >
                  <TileLayer
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />
                  <ChangeMapView center={mapCenter} />

                  {/* Render Custom Teal Markers */}
                  {filteredKendras.map((k) => {
                    const isSelected = selectedKendra?.kendra_id === k.kendra_id;
                    const markerIcon = L.divIcon({
                      className: 'custom-kendra-pin',
                      html: `<div class="pin-marker ${isSelected ? 'is-selected' : ''}"></div>`,
                      iconSize: [30, 30],
                      iconAnchor: [15, 30],
                      popupAnchor: [0, -30]
                    });

                    return (
                      <Marker
                        key={k.kendra_id}
                        position={[k.lat, k.lng]}
                        icon={markerIcon}
                        eventHandlers={{
                          click: () => {
                            setSelectedKendra(k);
                            setMapCenter({ lat: k.lat, lng: k.lng });
                          }
                        }}
                      />
                    );
                  })}

                  {/* Single Controlled Popup to guarantee sync with selected card */}
                  {selectedKendra && (
                    <Popup
                      position={[selectedKendra.lat, selectedKendra.lng]}
                      onClose={() => setSelectedKendra(null)}
                    >
                      <div className="map-popup-content">
                        <h4 className="popup-kendra-name font-semibold">{selectedKendra.name}</h4>
                        <p className="popup-kendra-address">{selectedKendra.address}</p>
                        {selectedKendra.distance !== null && (
                          <span className="popup-kendra-distance text-primary font-bold">
                            {selectedKendra.distance.toFixed(1)} km away
                          </span>
                        )}
                      </div>
                    </Popup>
                  )}
                </MapContainer>
              )}
            </div>

            {/* Expanded List mode */}
            {showAll && (
              <div className="kendra-expanded-list-section">
                <div className="expanded-list-header">
                  <h3 className="expanded-title font-semibold text-lg">Nearby Locations ({filteredKendras.length})</h3>
                  <button className="back-to-rail-btn text-primary font-bold text-sm" onClick={() => setShowAll(false)}>
                    Close List
                  </button>
                </div>
                <div className="expanded-list-scroll">
                  {filteredKendras.map((k) => {
                    const isSelected = selectedKendra?.kendra_id === k.kendra_id;
                    return (
                      <div
                        key={k.kendra_id}
                        className={`expanded-kendra-card ${isSelected ? 'is-selected' : ''}`}
                        onClick={() => handleSelectKendra(k)}
                      >
                        <div className="card-top">
                          <h4 className="expanded-kendra-name font-semibold">{k.name}</h4>
                          {k.distance !== null && (
                            <span className="expanded-kendra-distance font-bold text-primary">
                              {k.distance.toFixed(1)} km
                            </span>
                          )}
                        </div>
                        <p className="expanded-kendra-address text-sm">{k.address}</p>
                        <div className="card-footer">
                          <span className="card-footer-pincode text-xs text-muted">PIN: {k.pincode} | {k.district}</span>
                          <a
                            href={`https://maps.google.com/?q=${k.lat},${k.lng}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="directions-link text-primary font-semibold text-xs"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <span>Get Directions</span>
                            <ExternalLink size={12} />
                          </a>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

          </div>
        )}

      </div>
    </div>
  );
};

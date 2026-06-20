/**
 * API Client for communicating with the PrescriptIQ backend.
 * In development: uses Vite proxy (relative /api/* → localhost:8000)
 * In production: uses VITE_API_BASE_URL env var (Railway deployment)
 */

const API_BASE = import.meta.env.DEV
  ? '/api'
  : 'https://rait-acm-kleosicemen-production.up.railway.app/api';

class ApiError extends Error {
  constructor(status, data) {
    super(data.message || 'API Error');
    this.status = status;
    this.data = data;
    this.code = data.code || 'UNKNOWN_ERROR';
    this.recoverable = data.recoverable !== false;
    this.fallback_action = data.fallback_action || 'retry';
  }
}

async function request(endpoint, options = {}) {
  const url = `${API_BASE}${endpoint}`;
  
  const defaultHeaders = {};
  if (!(options.body instanceof FormData)) {
    defaultHeaders['Content-Type'] = 'application/json';
  }

  const response = await fetch(url, {
    ...options,
    headers: {
      ...defaultHeaders,
      ...options.headers,
    },
  });

  // Handle blob responses (e.g. PDF/Image generation)
  if (response.headers.get('content-type')?.includes('application/pdf') || 
      response.headers.get('content-type')?.includes('image/png')) {
    if (!response.ok) {
      throw new ApiError(response.status, { message: 'File download failed' });
    }
    return response.blob();
  }

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new ApiError(response.status, data);
  }

  return data;
}

export const api = {
  /**
   * Process symptom voice input
   * @param {string} audioBase64 
   * @param {string} language ('auto', 'en', 'hi', 'mr')
   */
  processSymptomVoice: async (audioBase64, language = 'auto') => {
    return request('/voice', {
      method: 'POST',
      body: JSON.stringify({ audio_base64: audioBase64, language }),
    });
  },

  /**
   * Process prescription image via OCR (3-tier: EasyOCR → Groq vision → Qwen fallback)
   * @param {string} imageBase64 
   * @param {string} prescriptionType 
   */
  processPrescriptionOcr: async (imageBase64, prescriptionType = 'auto') => {
    return request('/ocr', {
      method: 'POST',
      body: JSON.stringify({ image_base64: imageBase64, prescription_type: prescriptionType }),
    });
  },

  /**
   * Process prescription image via dual-model OCR (Groq + Qwen in parallel → consensus)
   * Returns ConsensedMedicine[] with resolution_state per medicine:
   *   consensus_verified, consensus_bridged, model_a_only, model_b_only, disagreement, unresolved
   * @param {string} imageBase64
   * @param {string} prescriptionType
   */
  processPrescriptionDualOcr: async (imageBase64, prescriptionType = 'auto') => {
    return request('/ocr/dual', {
      method: 'POST',
      body: JSON.stringify({ image_base64: imageBase64, prescription_type: prescriptionType }),
    });
  },

  /**
   * Process prescription voice input
   * @param {string} audioBase64 
   * @param {string} language 
   */
  processPrescriptionVoice: async (audioBase64, language = 'auto') => {
    return request('/voice/prescribe', {
      method: 'POST',
      body: JSON.stringify({ audio_base64: audioBase64, language }),
    });
  },

  /**
   * Resolve medicines pipeline
   * @param {Array} medicines 
   * @param {Array} symptoms 
   * @param {string} pincode 
   * @param {Array} allergyProfile 
   * @param {number|null} lat - GPS latitude for kendra lookup
   * @param {number|null} lon - GPS longitude for kendra lookup
   */
  resolveMedicines: async (medicines, symptoms = [], pincode = "", allergyProfile = [], lat = null, lon = null) => {
    return request('/resolve', {
      method: 'POST',
      body: JSON.stringify({
        medicines,
        symptoms,
        patient_pincode: pincode,
        allergy_profile: allergyProfile,
        ...(lat !== null && lon !== null ? { lat, lon } : {})
      }),
    });
  },

  /**
   * Download Transparency Card as PDF
   */
  downloadCardPdf: async (prescriptionData, nearestKendras = [], prescriptionId = 'export') => {
    return request('/card/generate', {
      method: 'POST',
      body: JSON.stringify({
        prescription_id: prescriptionId,
        prescription_data: prescriptionData,
        nearest_kendras: nearestKendras
      }),
    });
  },

  /**
   * Download Transparency Card as PNG Image
   */
  downloadCardImage: async (prescriptionData, nearestKendras = [], prescriptionId = 'export') => {
    return request('/card/image', {
      method: 'POST',
      body: JSON.stringify({
        prescription_id: prescriptionId,
        prescription_data: prescriptionData,
        nearest_kendras: nearestKendras
      }),
    });
  },

  /**
   * Export history as PDF
   */
  exportHistoryPdf: async (historyRecords, patientName) => {
    return request('/history/export_pdf', {
      method: 'POST',
      body: JSON.stringify({
        history_records: historyRecords,
        patient_name: patientName
      }),
    });
  },

  /**
   * Look up CGHS ceiling rates for diagnostic tests
   * @param {Array<string>} tests - test names from OCR or manual entry
   */
  lookupDiagnostics: async (tests) => {
    return request('/diagnostics', {
      method: 'POST',
      body: JSON.stringify({ tests }),
    });
  },

  /**
   * Extract symptoms from text input using backend LLM
   * @param {string} text
   */
  extractSymptomsFromText: async (text) => {
    return request('/voice/extract-symptoms-text', {
      method: 'POST',
      body: JSON.stringify({ text }),
    });
  },

  /**
   * Check drug-drug interactions for a list of salt names
   * @param {Array<string>} salts
   */
  checkInteractions: async (salts) => {
    return request('/interactions/check', {
      method: 'POST',
      body: JSON.stringify({ salts }),
    });
  },

  /**
   * Search medicines autocomplete
   * @param {string} query
   */
  searchMedicines: async (query) => {
    return request(`/medicines/autocomplete?q=${encodeURIComponent(query)}`);
  },

  /**
   * Fetch ICMR-NIN dietary & lifestyle co-prescription guidelines
   * Uses identical base URL construction (API_BASE + request()) as all other functions.
   * @param {Array<string>} medicines - list of resolved active ingredient or medicine names
   */
  getIcmrGuidelines: async (medicines) => {
    return request('/icmr/guidelines', {
      method: 'POST',
      body: JSON.stringify({ medicines }),
    });
  },
};

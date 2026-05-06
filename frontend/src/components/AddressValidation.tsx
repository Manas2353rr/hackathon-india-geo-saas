import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { apiClient } from '../services/api';
import { AddressRequest, AddressResponse, RBIZoneType } from '../types';

const INDIAN_STATES = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh',
  'Goa', 'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka',
  'Kerala', 'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya',
  'Mizoram', 'Nagaland', 'Odisha', 'Punjab', 'Rajasthan', 'Sikkim',
  'Tamil Nadu', 'Telangana', 'Tripura', 'Uttar Pradesh', 'Uttarakhand',
  'West Bengal', 'Andaman and Nicobar Islands', 'Chandigarh',
  'Dadra and Nagar Haveli and Daman and Diu', 'Delhi',
  'Jammu and Kashmir', 'Ladakh', 'Lakshadweep', 'Puducherry',
];

function RBIZoneBadge({ zone }: { zone: RBIZoneType }) {
  const colors: Record<RBIZoneType, string> = {
    rural: 'bg-green-100 text-green-800',
    'semi-urban': 'bg-yellow-100 text-yellow-800',
    urban: 'bg-blue-100 text-blue-800',
    metro: 'bg-purple-100 text-purple-800',
  };

  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${colors[zone]}`}>
      {zone.replace('-', ' ').toUpperCase()}
    </span>
  );
}

function ConfidenceBar({ confidence }: { confidence: number }) {
  const percentage = Math.round(confidence * 100);
  const color =
    confidence >= 0.7 ? 'bg-green-500' :
    confidence >= 0.4 ? 'bg-yellow-500' : 'bg-red-500';

  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 bg-gray-100 rounded-full h-2">
        <div className={`h-2 rounded-full transition-all duration-500 ${color}`} style={{ width: `${percentage}%` }} />
      </div>
      <span className="text-sm font-semibold text-gray-700 w-12 text-right">{percentage}%</span>
    </div>
  );
}

export default function AddressValidation({ isDark: _isDark }: { isDark?: boolean }) {
  const [form, setForm] = useState<AddressRequest>({
    village: '',
    pincode: '',
    district: '',
    subdistrict: '',
    state: '',
  });

  const mutation = useMutation({
    mutationFn: (request: AddressRequest) => apiClient.validateAddress(request),
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const request: AddressRequest = {
      village: form.village,
      state: form.state,
      ...(form.pincode && { pincode: form.pincode }),
      ...(form.district && { district: form.district }),
      ...(form.subdistrict && { subdistrict: form.subdistrict }),
    };
    mutation.mutate(request);
  };

  const result = mutation.data as AddressResponse | undefined;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-gray-900">KYC Address Validation</h2>
        <p className="mt-1 text-sm text-gray-500">
          Validate Indian addresses against 6+ lakh village records with fuzzy matching and RBI zone classification.
        </p>
      </div>

      {/* Input Form */}
      <form onSubmit={handleSubmit} className="bg-white rounded-xl shadow-sm border border-gray-100 p-6 space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <div>
            <label htmlFor="village" className="block text-sm font-medium text-gray-700 mb-1.5">
              Village / Area Name *
            </label>
            <input
              id="village"
              type="text"
              required
              value={form.village}
              onChange={(e) => setForm({ ...form, village: e.target.value })}
              placeholder="e.g., Pangi"
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            />
          </div>

          <div>
            <label htmlFor="state" className="block text-sm font-medium text-gray-700 mb-1.5">
              State *
            </label>
            <select
              id="state"
              required
              value={form.state}
              onChange={(e) => setForm({ ...form, state: e.target.value })}
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            >
              <option value="">Select State</option>
              {INDIAN_STATES.map((state) => (
                <option key={state} value={state}>{state}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pincode" className="block text-sm font-medium text-gray-700 mb-1.5">
              Pincode
            </label>
            <input
              id="pincode"
              type="text"
              maxLength={6}
              value={form.pincode}
              onChange={(e) => setForm({ ...form, pincode: e.target.value })}
              placeholder="e.g., 176323"
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            />
          </div>

          <div>
            <label htmlFor="district" className="block text-sm font-medium text-gray-700 mb-1.5">
              District
            </label>
            <input
              id="district"
              type="text"
              value={form.district}
              onChange={(e) => setForm({ ...form, district: e.target.value })}
              placeholder="e.g., Chamba"
              className="block w-full rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all"
            />
          </div>
        </div>

        <div className="flex justify-end pt-2">
          <button
            type="submit"
            disabled={mutation.isPending}
            className="inline-flex items-center px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg shadow-sm transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2"
          >
            {mutation.isPending ? (
              <>
                <svg className="animate-spin -ml-1 mr-2 h-4 w-4 text-white" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Validating...
              </>
            ) : (
              'Validate Address'
            )}
          </button>
        </div>
      </form>

      {/* Error Display */}
      {mutation.isError && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-4 flex items-start gap-3">
          <svg className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" fill="currentColor" viewBox="0 0 20 20">
            <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8.707 7.293a1 1 0 00-1.414 1.414L8.586 10l-1.293 1.293a1 1 0 101.414 1.414L10 11.414l1.293 1.293a1 1 0 001.414-1.414L11.414 10l1.293-1.293a1 1 0 00-1.414-1.414L10 8.586 8.707 7.293z" clipRule="evenodd" />
          </svg>
          <p className="text-sm text-red-800">
            {(mutation.error as { message?: string })?.message || 'An error occurred while validating the address.'}
          </p>
        </div>
      )}

      {/* Results */}
      {result?.result && (
        <div className="space-y-4">
          {/* Validation Status */}
          <div className={`rounded-xl p-5 border ${result.result.is_valid ? 'bg-green-50 border-green-200' : 'bg-yellow-50 border-yellow-200'}`}>
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center ${result.result.is_valid ? 'bg-green-100' : 'bg-yellow-100'}`}>
                  {result.result.is_valid ? (
                    <svg className="w-5 h-5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                    </svg>
                  ) : (
                    <svg className="w-5 h-5 text-yellow-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L4.082 16.5c-.77.833.192 2.5 1.732 2.5z" />
                    </svg>
                  )}
                </div>
                <div>
                  <p className="font-semibold text-gray-900">
                    {result.result.is_valid ? 'Address Valid' : 'Address Needs Review'}
                  </p>
                  <p className="text-sm text-gray-600">
                    Processing time: {result.processing_time_ms.toFixed(0)}ms
                  </p>
                </div>
              </div>
              {result.result.rbi_zone && <RBIZoneBadge zone={result.result.rbi_zone} />}
            </div>
            <div className="mt-4">
              <p className="text-sm text-gray-600 mb-2">Confidence Score</p>
              <ConfidenceBar confidence={result.result.confidence} />
            </div>
          </div>

          {/* Matched Village */}
          {result.result.matched_village && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">Best Match</h3>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div>
                  <span className="text-gray-500 text-xs">Village</span>
                  <p className="font-medium text-gray-900 mt-0.5">{result.result.matched_village.area_name}</p>
                </div>
                <div>
                  <span className="text-gray-500 text-xs">District</span>
                  <p className="font-medium text-gray-900 mt-0.5">{result.result.matched_village.district_name}</p>
                </div>
                <div>
                  <span className="text-gray-500 text-xs">State</span>
                  <p className="font-medium text-gray-900 mt-0.5">{result.result.matched_village.state_name}</p>
                </div>
                <div>
                  <span className="text-gray-500 text-xs">Pincode</span>
                  <p className="font-medium text-gray-900 mt-0.5">{result.result.matched_village.pincode || 'N/A'}</p>
                </div>
              </div>
            </div>
          )}

          {/* Alternative Matches */}
          {result.result.alternative_matches.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
              <h3 className="text-sm font-semibold text-gray-900 mb-4">
                Alternative Matches ({result.result.alternative_matches.length})
              </h3>
              <div className="space-y-2">
                {result.result.alternative_matches.map((match, idx) => (
                  <div key={idx} className="flex items-center justify-between py-2.5 border-b border-gray-50 last:border-0">
                    <div className="text-sm">
                      <span className="font-medium text-gray-900">{match.area_name}</span>
                      <span className="text-gray-500 ml-2">
                        {match.district_name}, {match.state_name}
                      </span>
                    </div>
                    <div className="text-sm font-medium text-gray-700">
                      {Math.round(match.confidence * 100)}%
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Validation Errors */}
          {result.result.validation_errors.length > 0 && (
            <div className="bg-red-50 border border-red-200 rounded-xl p-5">
              <h3 className="text-sm font-semibold text-red-800 mb-2">Validation Issues</h3>
              <ul className="list-disc list-inside text-sm text-red-700 space-y-1">
                {result.result.validation_errors.map((err, idx) => (
                  <li key={idx}>{err}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

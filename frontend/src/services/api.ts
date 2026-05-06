import axios, { AxiosError, AxiosInstance } from 'axios';
import {
  AddressRequest,
  AddressResponse,
  ErrorResponse,
  HealthResponse,
  OrchestratorResponse,
  QueryRequest,
  ScoringRequest,
  ScoringResponse,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const STORAGE_KEY = 'igsp_api_key';

export function getStoredApiKey(): string | null {
  return localStorage.getItem(STORAGE_KEY);
}

export function setStoredApiKey(key: string): void {
  localStorage.setItem(STORAGE_KEY, key);
}

export function clearStoredApiKey(): void {
  localStorage.removeItem(STORAGE_KEY);
}

class ApiClient {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: API_BASE_URL,
      timeout: 30000,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Request interceptor to attach API key from localStorage
    this.client.interceptors.request.use((config) => {
      const apiKey = getStoredApiKey();
      if (apiKey) {
        config.headers['X-API-Key'] = apiKey;
      }
      return config;
    });

    // Response interceptor for error handling
    this.client.interceptors.response.use(
      (response) => response,
      (error: AxiosError<ErrorResponse>) => {
        if (error.response) {
          const status = error.response.status;
          const data = error.response.data;

          if (status === 401) {
            console.error('Authentication failed: Invalid API key');
          } else if (status === 429) {
            console.error('Rate limit exceeded. Please wait before retrying.');
          } else if (status === 503) {
            console.error('Service unavailable. Database may be down.');
          }

          return Promise.reject({
            status,
            message: data?.message || error.message,
            detail: data?.detail,
          });
        }

        return Promise.reject({
          status: 0,
          message: 'Network error. Please check your connection.',
        });
      }
    );
  }

  // Health check - actually pings the endpoint with short timeout
  async checkHealth(): Promise<{ connected: boolean; data?: HealthResponse }> {
    try {
      const response = await this.client.get<HealthResponse>('/health', {
        timeout: 5000, // 5 second timeout for health checks
      });
      return { connected: true, data: response.data };
    } catch {
      return { connected: false };
    }
  }

  // Health check (returns data or throws)
  async getHealth(): Promise<HealthResponse> {
    const response = await this.client.get<HealthResponse>('/health');
    return response.data;
  }

  // Address validation
  async validateAddress(request: AddressRequest): Promise<AddressResponse> {
    const response = await this.client.post<AddressResponse>(
      '/api/v1/validate/address',
      request
    );
    return response.data;
  }

  // District scoring
  async scoreDistrict(request: ScoringRequest): Promise<ScoringResponse> {
    const response = await this.client.post<ScoringResponse>(
      '/api/v1/score/district',
      request
    );
    return response.data;
  }

  // Natural language query
  async query(request: QueryRequest): Promise<OrchestratorResponse> {
    const response = await this.client.post<OrchestratorResponse>(
      '/api/v1/query',
      request
    );
    return response.data;
  }

  // Village enrichment
  async enrichVillage(village: string, state: string) {
    const response = await this.client.post('/api/v1/enrich/village', {
      village,
      state,
    });
    return response.data;
  }

  // Pincode resolution
  async resolvePincode(pincode: string) {
    const response = await this.client.post('/api/v1/resolve/pincode', {
      pincode,
    });
    return response.data;
  }
}

export const apiClient = new ApiClient();

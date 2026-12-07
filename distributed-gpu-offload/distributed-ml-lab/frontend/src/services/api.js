import axios from 'axios';

const API_BASE_URL = window.location.origin.includes('3000') 
  ? 'http://localhost:8000/api' 
  : `${window.location.origin}/api`;

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const fetchWorkers = async () => {
  const res = await api.get('/workers');
  return res.data;
};

export const fetchTasks = async () => {
  const res = await api.get('/tasks');
  return res.data;
};

export const fetchTaskById = async (taskId) => {
  const res = await api.get(`/tasks/${taskId}`);
  return res.data;
};

export const startBasicDemo = async (numCalculations = 100000, requestedWorkers = 3) => {
  const res = await api.post('/tasks/basic-demo', {
    num_calculations: numCalculations,
    requested_workers: requestedWorkers
  });
  return res.data;
};

export const startMLTraining = async (payload) => {
  const res = await api.post('/tasks/ml-train', payload);
  return res.data;
};

export const runComparisonBenchmark = async (payload) => {
  const res = await api.post('/experiments/run-comparison', payload);
  return res.data;
};

export const fetchDatasets = async () => {
  const res = await api.get('/datasets');
  return res.data;
};

export const fetchDatasetSummary = async (name) => {
  const res = await api.get(`/datasets/${name}/summary`);
  return res.data;
};

export const uploadDataset = async (formData) => {
  const res = await api.post('/datasets/upload', formData, {
    headers: {
      'Content-Type': 'multipart/form-data'
    }
  });
  return res.data;
};

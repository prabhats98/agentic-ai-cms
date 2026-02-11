import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import { Contract } from '../../types';

interface ContractsState {
  contracts: Contract[];
  loading: boolean;
  error: string | null;
}

const initialState: ContractsState = {
  contracts: [],
  loading: false,
  error: null,
};

const contractsSlice = createSlice({
  name: 'contracts',
  initialState,
  reducers: {
    setContracts: (state, action: PayloadAction<Contract[]>) => {
      state.contracts = action.payload;
    },
    setLoading: (state, action: PayloadAction<boolean>) => {
      state.loading = action.payload;
    },
    setError: (state, action: PayloadAction<string | null>) => {
      state.error = action.payload;
    },
    // WebSocket-based reducers
    contractCreated: (state, action: PayloadAction<Contract>) => {
      state.contracts.push(action.payload);
    },
    contractUpdated: (state, action: PayloadAction<Contract>) => {
      const index = state.contracts.findIndex(c => c.id === action.payload.id);
      if (index !== -1) {
        state.contracts[index] = action.payload;
      }
    },
    contractDeleted: (state, action: PayloadAction<{id: string}>) => {
      state.contracts = state.contracts.filter(c => c.id !== action.payload.id);
    },
  },
});

export const { 
  setContracts, 
  setLoading, 
  setError, 
  contractCreated, 
  contractUpdated, 
  contractDeleted 
} = contractsSlice.actions;

export default contractsSlice.reducer; 
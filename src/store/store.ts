import { configureStore } from '@reduxjs/toolkit';
import authReducer from '../features/auth/authSlice';
import contractsReducer from '../features/contracts/contractsSlice';
import clausesReducer from '../features/clauses/clausesSlice';
import taxonomiesReducer from '../features/taxonomies/taxonomiesSlice';
import connectorsReducer from '../features/connectors/connectorsSlice';
import alertsReducer from '../features/alerts/alertsSlice';

export const store = configureStore({
  reducer: {
    auth: authReducer,
    contracts: contractsReducer,
    clauses: clausesReducer,
    taxonomies: taxonomiesReducer,
    connectors: connectorsReducer,
    alerts: alertsReducer,
  },
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch; 
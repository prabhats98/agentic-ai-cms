import React from 'react';
import { Box, Typography, Paper, Button, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, Dialog, DialogTitle, DialogContent, DialogActions, TextField, Select, MenuItem, IconButton } from '@mui/material';
import { Add as AddIcon, Edit as EditIcon, Delete as DeleteIcon } from '@mui/icons-material';
import api from '../../api';

interface ValidationRuleCondition {
  type: string;
  field: string;
  value?: string;
}

interface ValidationRule {
  id?: string;
  name: string;
  description?: string;
  applies_to?: Record<string, any>;
  severity: 'warning' | 'critical';
  conditions: ValidationRuleCondition[];
  enabled: boolean;
  created_at?: string;
  updated_at?: string;
}

const defaultRule: ValidationRule = {
  name: '',
  description: '',
  applies_to: {},
  severity: 'warning',
  conditions: [],
  enabled: true,
};

const ValidationRulesPage: React.FC = () => {
  const [rules, setRules] = React.useState<ValidationRule[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [open, setOpen] = React.useState(false);
  const [editing, setEditing] = React.useState<ValidationRule | null>(null);

  const loadRules = async () => {
    try {
      setLoading(true);
      const res = await api.get('/validation-rules');
      setRules(res.data || []);
    } finally {
      setLoading(false);
    }
  };

  React.useEffect(() => { loadRules(); }, []);

  const handleOpenCreate = () => {
    setEditing({ ...defaultRule });
    setOpen(true);
  };

  const handleEdit = (rule: ValidationRule) => {
    setEditing({ ...rule });
    setOpen(true);
  };

  const handleDelete = async (rule: ValidationRule) => {
    if (!rule.id) return;
    await api.delete(`/validation-rules/${rule.id}`);
    await loadRules();
  };

  const handleSave = async () => {
    if (!editing) return;
    if (editing.id) {
      await api.put(`/validation-rules/${editing.id}`, editing);
    } else {
      await api.post('/validation-rules', editing);
    }
    setOpen(false);
    setEditing(null);
    await loadRules();
  };

  const addCondition = () => {
    if (!editing) return;
    setEditing({ ...editing, conditions: [...editing.conditions, { type: 'contains_text', field: 'clause_text', value: '' }] });
  };

  const updateCondition = (idx: number, patch: Partial<ValidationRuleCondition>) => {
    if (!editing) return;
    const next = editing.conditions.slice();
    next[idx] = { ...next[idx], ...patch } as ValidationRuleCondition;
    setEditing({ ...editing, conditions: next });
  };

  const removeCondition = (idx: number) => {
    if (!editing) return;
    const next = editing.conditions.slice();
    next.splice(idx, 1);
    setEditing({ ...editing, conditions: next });
  };

  return (
    <Box sx={{ maxWidth: 1100, mx: 'auto', p: 3 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 2 }}>
        <Typography variant="h5" sx={{ fontWeight: 700, color: '#2B3A8B' }}>Validation Rules</Typography>
        <Button variant="contained" startIcon={<AddIcon />} onClick={handleOpenCreate}>New Rule</Button>
      </Box>

      <Paper>
        <TableContainer>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell>Name</TableCell>
                <TableCell>Severity</TableCell>
                <TableCell>Enabled</TableCell>
                <TableCell>Conditions</TableCell>
                <TableCell>Updated</TableCell>
                <TableCell align="right">Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rules.map(rule => (
                <TableRow key={rule.id}>
                  <TableCell>{rule.name}</TableCell>
                  <TableCell>{rule.severity}</TableCell>
                  <TableCell>{rule.enabled ? 'Yes' : 'No'}</TableCell>
                  <TableCell>{rule.conditions?.length || 0}</TableCell>
                  <TableCell>{rule.updated_at || '-'}</TableCell>
                  <TableCell align="right">
                    <IconButton size="small" onClick={() => handleEdit(rule)}><EditIcon /></IconButton>
                    <IconButton size="small" color="error" onClick={() => handleDelete(rule)}><DeleteIcon /></IconButton>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>
      </Paper>

      <Dialog open={open} onClose={() => setOpen(false)} maxWidth="md" fullWidth>
        <DialogTitle>{editing?.id ? 'Edit Rule' : 'Create Rule'}</DialogTitle>
        <DialogContent>
          <Box sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 2, mt: 1 }}>
            <TextField label="Name" value={editing?.name || ''} onChange={e => setEditing(prev => ({ ...(prev as ValidationRule), name: e.target.value }))} />
            <Select value={editing?.severity || 'warning'} onChange={e => setEditing(prev => ({ ...(prev as ValidationRule), severity: e.target.value as any }))}>
              <MenuItem value="warning">warning</MenuItem>
              <MenuItem value="critical">critical</MenuItem>
            </Select>
            <TextField label="Description" value={editing?.description || ''} onChange={e => setEditing(prev => ({ ...(prev as ValidationRule), description: e.target.value }))} fullWidth multiline rows={2} sx={{ gridColumn: '1 / span 2' }} />
          </Box>

          <Box sx={{ mt: 2 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>Conditions</Typography>
            {editing?.conditions?.map((cond, idx) => (
              <Box key={idx} sx={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr auto', gap: 1, mb: 1 }}>
                <Select value={cond.type} onChange={e => updateCondition(idx, { type: e.target.value })}>
                  <MenuItem value="contains_text">contains_text</MenuItem>
                  <MenuItem value="regex_match">regex_match</MenuItem>
                  <MenuItem value="required_field_present">required_field_present</MenuItem>
                </Select>
                <TextField label="Field" value={cond.field} onChange={e => updateCondition(idx, { field: e.target.value })} placeholder="clause_text or extracted_data.key" />
                <TextField label="Value" value={cond.value || ''} onChange={e => updateCondition(idx, { value: e.target.value })} placeholder="text or regex (if needed)" />
                <IconButton onClick={() => removeCondition(idx)} color="error"><DeleteIcon /></IconButton>
              </Box>
            ))}

            <Button variant="outlined" onClick={addCondition} startIcon={<AddIcon />}>Add condition</Button>
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="contained" onClick={handleSave}>Save</Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ValidationRulesPage;



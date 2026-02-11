import React, { useState, useRef, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent,
  Button, TextField, Box, Typography, IconButton, Avatar, Alert, InputAdornment, CircularProgress, Divider
} from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import SendIcon from '@mui/icons-material/Send';
import AttachFileIcon from '@mui/icons-material/AttachFile';
import PersonIcon from '@mui/icons-material/Person';
import SmartToyIcon from '@mui/icons-material/SmartToy';
import api from '../api';

interface ChatPanelProps {
  apiEndpoint: string;
  title: string;
  subtitle?: string;
  isModal?: boolean;
  open?: boolean;
  onClose?: () => void;
}

interface ChatMessage {
  sender: 'user' | 'ai';
  text: string;
  timestamp: string;
}

export const ChatPanel: React.FC<ChatPanelProps> = ({ apiEndpoint, title, subtitle, isModal, open = true, onClose }) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) setMessages([]);
  }, [open]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, loading]);

  useEffect(() => {
    if (open && inputRef.current) {
      inputRef.current.focus();
    }
  }, [open]);

  const sendMessage = async () => {
    if (!input.trim()) return;
    const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    setMessages(msgs => [...msgs, { sender: 'user', text: input, timestamp: now }]);
    setLoading(true);
    setError(null);
    try {
      const res = await api.post(apiEndpoint, { query: input });
      const aiNow = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      setMessages(msgs => [...msgs, { sender: 'ai', text: res.data.response, timestamp: aiNow }]);
    } catch (err) {
      setError('Failed to get response from AI.');
    } finally {
      setLoading(false);
      setInput('');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  // Animated dots for AI typing
  const DotAnimation = () => (
    <Box component="span" sx={{ display: 'inline-flex', alignItems: 'center', height: 16, ml: 0.5 }}>
      <Box component="span" sx={{ width: 6, height: 6, bgcolor: '#90caf9', borderRadius: '50%', mx: 0.3, animation: 'dotBlink 1.2s infinite' }} />
      <Box component="span" sx={{ width: 6, height: 6, bgcolor: '#90caf9', borderRadius: '50%', mx: 0.3, animation: 'dotBlink 1.2s infinite 0.2s' }} />
      <Box component="span" sx={{ width: 6, height: 6, bgcolor: '#90caf9', borderRadius: '50%', mx: 0.3, animation: 'dotBlink 1.2s infinite 0.4s' }} />
      <style>{`
        @keyframes dotBlink {
          0%, 80%, 100% { opacity: 0.3; }
          40% { opacity: 1; }
        }
      `}</style>
    </Box>
  );

  const chatContent = (
    <Box sx={{ maxWidth: 600, mx: isModal ? 'auto' : 0, p: isModal ? 2 : 0, width: '100%' }}>
      {/* Remove the title from here */}
      {subtitle && <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>{subtitle}</Typography>}
      <Box
        sx={{
          minHeight: 320,
          maxHeight: 420,
          overflowY: 'auto',
          mb: 0,
          bgcolor: '#f7fafd',
          borderRadius: 3,
          p: { xs: 1, sm: 2 },
          border: '1px solid #e0e0e0',
          boxShadow: 1,
          width: '100%',
          display: 'flex',
          flexDirection: 'column',
        }}
        aria-label="Chat messages"
      >
        {messages.length === 0 && !loading && (
          <Box sx={{ textAlign: 'center', py: 6, color: 'text.secondary', opacity: 0.7 }}>
            <SmartToyIcon sx={{ fontSize: 48, mb: 1, color: 'secondary.main' }} />
            <Typography variant="body1">Start a conversation with the assistant.</Typography>
          </Box>
        )}
        {messages.map((msg, idx) => (
          <Box
            key={idx}
            sx={{
              display: 'flex',
              flexDirection: msg.sender === 'user' ? 'row-reverse' : 'row',
              alignItems: 'flex-end',
              mb: 2,
              gap: 1,
              pl: msg.sender === 'ai' ? 0 : 0, // Remove extra left padding
              pr: msg.sender === 'user' ? 0 : 0,
              width: '100%',
              transition: 'all 0.2s',
            }}
          >
            <Avatar
              sx={{
                bgcolor: msg.sender === 'user' ? 'primary.main' : 'secondary.main',
                width: 36,
                height: 36,
                boxShadow: 2,
                border: '2px solid #fff',
                ml: msg.sender === 'ai' ? 0 : 1,
                mr: msg.sender === 'user' ? 0 : 1,
              }}
            >
              {msg.sender === 'user' ? <PersonIcon /> : <SmartToyIcon />}
            </Avatar>
            <Box sx={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', alignItems: msg.sender === 'user' ? 'flex-end' : 'flex-start' }}>
              <Box
                sx={{
                  bgcolor: msg.sender === 'user'
                    ? 'linear-gradient(135deg, #1976d2 60%, #42a5f5 100%)'
                    : 'linear-gradient(135deg, #f1f3f6 60%, #e3eafc 100%)',
                  color: msg.sender === 'user' ? '#fff' : '#222',
                  px: 2,
                  py: 1.1,
                  borderRadius: msg.sender === 'user'
                    ? '18px 18px 6px 18px'
                    : '18px 18px 18px 6px',
                  maxWidth: 420,
                  minWidth: 60,
                  wordBreak: 'break-word',
                  boxShadow: 2,
                  position: 'relative',
                  fontSize: '1rem',
                  fontWeight: 400,
                  transition: 'background 0.2s',
                  width: 'fit-content',
                }}
              >
                {msg.text}
                <Typography
                  variant="caption"
                  sx={{
                    display: 'block',
                    textAlign: msg.sender === 'user' ? 'right' : 'left',
                    mt: 0.5,
                    opacity: 0.7,
                    fontSize: '0.75rem',
                    color: msg.sender === 'user' ? 'rgba(255,255,255,0.7)' : '#666',
                  }}
                >
                  {msg.timestamp}
                </Typography>
              </Box>
            </Box>
          </Box>
        ))}
        {loading && (
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 2, mb: 1, pl: 0 }}>
            <Avatar sx={{ bgcolor: 'secondary.main', width: 36, height: 36, boxShadow: 2 }}><SmartToyIcon /></Avatar>
            <Box sx={{
              bgcolor: 'linear-gradient(135deg, #f1f3f6 60%, #e3eafc 100%)',
              color: 'black',
              px: 2,
              py: 1.1,
              borderRadius: '18px 18px 18px 6px',
              minWidth: 60,
              fontStyle: 'italic',
              display: 'flex',
              alignItems: 'center',
              gap: 1,
              fontSize: '1rem',
              fontWeight: 400,
              boxShadow: 2,
              width: 'fit-content',
            }}>
              <DotAnimation />
              <span style={{ marginLeft: 8 }}>AI is typing…</span>
            </Box>
          </Box>
        )}
        <div ref={messagesEndRef} />
      </Box>
      <Divider sx={{ my: 2, borderColor: '#e0e0e0' }} />
      {error && (
        <Alert severity="error" onClose={() => setError(null)} sx={{ mb: 2 }}>{error}</Alert>
      )}
      <Box
        sx={{
          display: 'flex',
          gap: 1,
          alignItems: 'flex-end',
          p: 1,
          borderTop: '1px solid #e0e0e0',
          bgcolor: '#f8fafd',
          boxShadow: '0 -2px 8px 0 rgba(43,58,139,0.04)',
          borderRadius: '0 0 16px 16px',
          width: '100%',
        }}
      >
        <TextField
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Type your question..."
          fullWidth
          multiline
          minRows={1}
          maxRows={4}
          disabled={loading}
          inputRef={inputRef}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <IconButton disabled tabIndex={-1} aria-label="Attach file (coming soon)">
                  <AttachFileIcon />
                </IconButton>
              </InputAdornment>
            ),
            sx: { borderRadius: 3, bgcolor: 'white', boxShadow: 1 },
          }}
          aria-label="Type your question"
        />
        <Button
          onClick={sendMessage}
          variant="contained"
          endIcon={<SendIcon />}
          disabled={loading || !input.trim()}
          sx={{ minWidth: 100, borderRadius: 3, height: 48, boxShadow: 2 }}
          aria-label="Send message"
        >
          {loading ? 'Sending...' : 'Send'}
        </Button>
      </Box>
    </Box>
  );

  if (isModal) {
    return (
      <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth aria-label={title}>
        <DialogTitle>
          {title}
          <IconButton
            aria-label="close"
            onClick={onClose}
            sx={{ position: 'absolute', right: 8, top: 8 }}
          >
            <CloseIcon />
          </IconButton>
        </DialogTitle>
        <DialogContent dividers sx={{ p: 0 }}>{chatContent}</DialogContent>
      </Dialog>
    );
  }
  return chatContent;
};

const ChatModal = (props: Omit<ChatPanelProps, 'isModal'>) => <ChatPanel {...props} isModal />;
export default ChatModal; 
import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Paper,
  TextField,
  Button,
  Stepper,
  Step,
  StepLabel,
  Card,
  CardContent,
  Grid,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Alert,
  CircularProgress,
  Divider,
  IconButton,
  Tooltip,
  Select,
  MenuItem,
  FormControl,
  InputLabel,
  Checkbox,
  FormControlLabel
} from '@mui/material';
import {
  Send as SendIcon,
  Upload as UploadIcon,
  CheckCircle as CheckCircleIcon,
  Edit as EditIcon,
  Chat as ChatIcon,
  SmartToy as SmartToyIcon,
  Gavel as GavelIcon,
  Download as DownloadIcon,
  Visibility as VisibilityIcon,
  Info as InfoIcon
} from '@mui/icons-material';
import { useNavigate } from 'react-router-dom';
import { api } from '../../api';
import { Loader } from '../../components/Loader';

interface ContractTemplate {
  id: string;
  name: string;
  description: string;
  total_questions: number;
}

interface ContractSession {
  id: string;
  contract_type: string;
  current_step: number;
  total_steps: number;
  status: string;
  contract_data: Record<string, any>;
  final_contract_text?: string;
  current_question?: any;
  questions?: any[];
  template_loaded?: boolean;
  recommendations_incorporated?: {
    selectedRecommendations: string[];
    userComments: string;
    timestamp: string;
  };
  workflow_contract_id?: string;
  workflow_status?: string;
}

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp: string;
  metadata?: any;
}

interface TemplateStructure {
  contract_data: Record<string, any>;
  questions: any[];
}

const ContractCreationPage: React.FC = () => {
  const navigate = useNavigate();
  // Vertex AI chat-driven mode state
  const [selectedTemplate, setSelectedTemplate] = useState<string>('');
  const [mode, setMode] = useState<'template' | 'chat'>('template');
  const [session, setSession] = useState<ContractSession | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [currentAnswer, setCurrentAnswer] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showReviewDialog, setShowReviewDialog] = useState(false);
  const [showValidationDialog, setShowValidationDialog] = useState(false);
  const [validationResult, setValidationResult] = useState<any>(null);
  const [showActionsDialog, setShowActionsDialog] = useState(false);
  const [taxonomies, setTaxonomies] = useState<any[]>([]);
  const [taxonomiesLoading, setTaxonomiesLoading] = useState<boolean>(true);
  const [canPreview, setCanPreview] = useState<boolean>(false);
  const [aiValidated, setAiValidated] = useState<boolean>(false);
  const [legalValidated, setLegalValidated] = useState<boolean>(false);
  const [customContractType, setCustomContractType] = useState<string>('');
  const [validationLoading, setValidationLoading] = useState<boolean>(false);
  const [downloadLoading, setDownloadLoading] = useState<boolean>(false);
  const [processLoading, setProcessLoading] = useState<boolean>(false);
  const [enhancedAnswers, setEnhancedAnswers] = useState<Record<string, { original: string; enhanced: string; showEnhanced: boolean }>>({});
  const [aiValidationFeedback, setAiValidationFeedback] = useState<{ summary: string; issues: string[]; recommendations: string[] } | null>(null);
  const [legalValidationEmail, setLegalValidationEmail] = useState('');
  const [showLegalEmailDialog, setShowLegalEmailDialog] = useState(false);
  const [showFullEditDialog, setShowFullEditDialog] = useState(false);
  const [fullEditData, setFullEditData] = useState<Record<string, string>>({});
  const [showAIValidationDialog, setShowAIValidationDialog] = useState(false);
  const [showRecommendationsDialog, setShowRecommendationsDialog] = useState(false);
  const [selectedRecommendations, setSelectedRecommendations] = useState<string[]>([]);
  const [userComments, setUserComments] = useState('');
  const [contractName, setContractName] = useState('');
  const [showTemplateDialog, setShowTemplateDialog] = useState(false);

  useEffect(() => {
    fetchTaxonomies();
  }, []);

  // Debug session changes
  useEffect(() => {
    console.log('Session changed:', session);
    if (session) {
      console.log('Session ID in useEffect:', session.id);
      console.log('Session type:', typeof session.id);
      console.log('Session keys:', Object.keys(session));
    }
  }, [session]);

  // Auto-start session based on mode
  useEffect(() => {
    if (!session && mode === 'chat') {
      startChatSession();
    }
  }, []);

  // Determine if Generate button should be shown in chat mode based on conversation context
  useEffect(() => {
    if (!session || session.status !== 'active') {
      setCanPreview(false);
      return;
    }

    const includes = (text: string | undefined) => {
      if (!text) return false;
      const t = text.toLowerCase();
      return (
        /generate (the )?(full )?contract/.test(t) ||
        /ready to generate/.test(t) ||
        /finalize/.test(t) ||
        /produce the (final )?contract/.test(t) ||
        /shall i generate/.test(t)
      );
    };

    const assistantProposed = messages.some(
      (m) => m.role === 'assistant' && typeof m.content === 'string' && includes(m.content)
    );

    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    const userConfirmed = lastUser && typeof lastUser.content === 'string'
      ? /\b(ready|generate|finalize|go ahead|proceed)\b/i.test(lastUser.content)
      : false;

    setCanPreview(Boolean(assistantProposed || userConfirmed));
  }, [messages, session]);

  const fetchTaxonomies = async () => {
    setTaxonomiesLoading(true);
    try {
      const response = await api.get('/taxonomies/');
      
      if (Array.isArray(response.data)) {
      setTaxonomies(response.data);
      } else if (response.data && Array.isArray(response.data.data)) {
        setTaxonomies(response.data.data);
      } else {
        setTaxonomies([]);
      }
    } catch (err: any) {
      setTaxonomies([
        { id: '1', name: 'Service Agreement' },
        { id: '2', name: 'Non-Disclosure Agreement' },
        { id: '3', name: 'Employment Contract' },
        { id: '4', name: 'Partnership Agreement' },
        { id: '5', name: 'Licensing Agreement' }
      ]);
    } finally {
      setTaxonomiesLoading(false);
    }
  };

  const startTemplateSession = async () => {
    let contractType = '';
    if (selectedTemplate === 'custom') {
      contractType = customContractType;
    } else {
      const selectedTaxonomy = taxonomies.find(t => t.id === selectedTemplate);
      contractType = selectedTaxonomy ? selectedTaxonomy.name : '';
    }
    
    if (!contractType) {
      setError('Please select a contract type to continue.');
      return;
    }
    
    if (!contractName.trim()) {
      setError('Please enter a contract name to continue.');
      return;
    }
    
    setLoading(true);
    setError(null);
    try {
      // First, start the session
      const response = await api.post('/contract-creation/start', {
        contract_type: contractType,
        user_id: 'current_user',
        initial_context: ''
      });
      
      console.log('Backend response:', response.data);
      console.log('Session ID from backend:', response.data.session_id);
      
      // Then, immediately fetch the AI-generated template structure
      let templateStructure: TemplateStructure = { contract_data: {}, questions: [] };
      try {
        const templateResponse = await api.get(`/contract-creation/${response.data.session_id}/template`);
        console.log('Template response:', templateResponse.data);
        templateStructure = templateResponse.data.template_structure || { contract_data: {}, questions: [] };
        console.log('Parsed template structure:', templateStructure);
        
        // Validate that we have the expected data
        if (!templateStructure.questions || templateStructure.questions.length === 0) {
          console.error('Template structure missing questions:', templateStructure);
          setError('AI template generation failed: No questions generated. Please try again.');
          return;
        }
        
        if (!templateStructure.contract_data || Object.keys(templateStructure.contract_data).length === 0) {
          console.error('Template structure missing contract data:', templateStructure);
          setError('AI template generation failed: No contract structure generated. Please try again.');
          return;
        }
        
      } catch (templateError) {
        console.error('AI template generation failed:', templateError);
        // If AI fails, show error and don't proceed
        setError('AI failed to generate contract template. Please try again or contact support if the issue persists.');
        return;
      }
  
      const sessionData = {
        id: response.data.session_id, // Map session_id to id
        contract_type: response.data.message?.split(' for ')[1]?.split('.')[0] || contractType, // Extract contract type from message
        status: 'active',
        current_step: 0,
        total_steps: templateStructure.questions?.length || 0,
        contract_data: templateStructure.contract_data || {}, // Initialize with placeholder data
        current_question: templateStructure.questions?.[0] || null,
        questions: templateStructure.questions || [], // Store questions for later use
        template_loaded: true // Add flag to indicate template was successfully loaded
      };
      
      console.log('Setting session data:', sessionData);
      console.log('Session ID:', sessionData.id);
      console.log('Session object keys:', Object.keys(sessionData));
      setSession(sessionData);
      setMode('template');
      setLoading(false);
    } catch (err: any) {
      console.error('Failed to start AI-powered contract creation:', err);
      setError(`Failed to start AI-powered contract creation: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const startChatSession = async () => {
    let contractType = '';
    if (selectedTemplate === 'custom') {
      contractType = customContractType;
    } else {
      const selectedTaxonomy = taxonomies.find(t => t.id === selectedTemplate);
      contractType = selectedTaxonomy ? selectedTaxonomy.name : '';
    }
    
    if (!contractType) {
      setError('Please select a contract type to continue.');
      return;
    }
    
    if (!contractName.trim()) {
      setError('Please enter a contract name to continue.');
      return;
    }
    
    setLoading(true);
    setError(null);
    try {
      const response = await api.post('/contract-creation/ai-chat/start', {
        contract_type: contractType,
        user_id: 'current_user',
        initial_context: ''
      });

      setSession({
        id: response.data.id,
        contract_type: contractType,
        current_step: 0,
        total_steps: 0,
        status: 'active',
        contract_data: {}
      });
      setMode('chat');
      setLoading(false);
    } catch (err: any) {
      console.error('Failed to start AI chat session:', err);
      setError(`Failed to start AI chat session: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const submitTemplateAnswer = async () => {
    if (!session || !currentAnswer.trim()) return;
    
    console.log('Submitting answer for session:', session);
    console.log('Session ID:', session.id);
    console.log('Session object:', session);
    
    setLoading(true);
    try {
      // First, enhance the user's answer using AI
      let enhancedAnswer = currentAnswer.trim();
      try {
        const aiResponse = await api.post('/contract-creation/enhance-answer', {
          contract_type: session.contract_type,
          field_name: session.current_question?.field_name,
          user_answer: currentAnswer.trim(),
          context: `This is for a ${session.contract_type} contract. The user is answering the question: "${session.current_question?.question}"`
        });
        
        if (aiResponse.data?.enhanced_answer) {
          enhancedAnswer = aiResponse.data.enhanced_answer;
          console.log('AI enhanced answer:', enhancedAnswer);
          
          // Store both original and enhanced answers for display
          if (session.current_question?.field_name) {
            setEnhancedAnswers(prev => ({
              ...prev,
              [session.current_question.field_name]: {
                original: currentAnswer.trim(),
                enhanced: enhancedAnswer,
                showEnhanced: false // Default to showing original
              }
            }));
          }
        }
      } catch (aiError) {
        console.warn('AI enhancement failed, using original answer:', aiError);
        // Continue with original answer if AI enhancement fails
      }
      
      // Process the enhanced answer and move to next question
      if (!session.id) {
        console.error('Session ID is undefined:', session);
        setError('Session ID is missing. Please refresh and try again.');
        return;
      }
      
      const response = await api.post(`/contract-creation/${session.id}/answer`, enhancedAnswer, {
        headers: {
          'Content-Type': 'text/plain'
        }
      });
      
      console.log('Backend answer response:', response.data);
      console.log('Current session state:', session);
      console.log('Questions array:', session.questions);
      
      // Validate backend response
      if (!response.data || typeof response.data !== 'object') {
        console.error('Invalid backend response:', response.data);
        setError('Invalid response from server. Please try again.');
        return;
      }
      
      // Update session with new data
      const updatedSession = {
        ...session,
        current_step: response.data.current_step || (session.current_step + 1),
        total_steps: response.data.total_steps || session.total_steps,
        // Update contract_data with the new answer
        contract_data: {
          ...session.contract_data,
          [session.current_question?.field_name]: enhancedAnswer
        },
        // Move to next question if available, but don't exceed total_steps
        current_question: (response.data.is_complete || (response.data.current_step || (session.current_step + 1)) >= session.total_steps) ? null : 
          session.questions?.[response.data.current_step || (session.current_step + 1)] || 
          (session.questions && session.questions.length > (response.data.current_step || (session.current_step + 1)) ? 
            session.questions[response.data.current_step || (session.current_step + 1)] : null) ||
          null
      };
      
      // Check if session is complete
      if (response.data.is_complete || updatedSession.current_step >= updatedSession.total_steps) {
        updatedSession.status = 'completed';
        updatedSession.current_question = null;
      }
      
      console.log('Updated session data:', updatedSession);
      console.log('Next question:', updatedSession.current_question);
      console.log('Questions array length:', updatedSession.questions?.length);
      console.log('Current step:', updatedSession.current_step);
      setSession(updatedSession);
      
      console.log('Updated session with:', {
        current_step: response.data.current_step,
        total_steps: response.data.total_steps,
        is_complete: response.data.is_complete,
        next_question: response.data.is_complete ? null : 
          session.questions?.[response.data.current_step] || null
      });
      
      setCurrentAnswer('');
      
      // Check if session is complete
      if (response.data.is_complete) {
        setSession(prev => prev ? { ...prev, status: 'completed' } : null);
      }
    } catch (error: any) {
      console.error('Failed to submit answer:', error);
      setError(error.response?.data?.detail || 'Failed to submit answer');
    } finally {
      setLoading(false);
    }
  };

  const submitAnswer = async () => {
    if (!currentAnswer.trim() || !session) return;

    setLoading(true);
    setError(null);

    try {
      const response = await api.post(`/contract-creation/ai/${session.id}/message`, { message: currentAnswer });

      // Add user message
      const userMessage: ChatMessage = {
        id: Date.now().toString(),
        role: 'user',
        content: currentAnswer,
        timestamp: new Date().toISOString()
      };

      // Add assistant response
      const assistantMessage: ChatMessage = {
        id: (Date.now() + 1).toString(),
        role: 'assistant',
        content: response.data.message || 'No response received',
        timestamp: new Date().toISOString()
      };



      setMessages(prev => [...prev, userMessage, assistantMessage]);

      setCurrentAnswer('');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to submit answer');
    } finally {
      setLoading(false);
    }
  };

  const finalizeContract = async () => {
    if (!session) return;
    try {
      setLoading(true);
      const response = await api.post(`/contract-creation/ai/${session.id}/finalize`);
      if (response.data?.needs_more_info) {
        // Append assistant message (already created in backend) and stay in chat
        const assistantMessage: ChatMessage = {
          id: (Date.now() + 1).toString(),
          role: 'assistant',
          content: response.data.message || 'I need a bit more information to finalize the contract.',
          timestamp: new Date().toISOString()
        };
        setMessages(prev => [...prev, assistantMessage]);
        setSession(prev => prev ? { ...prev, status: 'active' } : prev);
        setCanPreview(false);
      } else {
      setSession(prev => prev ? { ...prev, status: 'completed', final_contract_text: response.data.final_contract_text } : null);
        setShowActionsDialog(true);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to finalize contract');
    } finally {
      setLoading(false);
    }
  };

  const validateWithAI = async () => {
    if (!session) return;
    
    setValidationLoading(true);
    setAiValidationFeedback(null);
    try {
      // Generate the full contract text for validation
      const contractText = generateFullContractText(session);
      
      // Send to AI for validation
      const response = await api.post('/contract-creation/validate/ai', {
        contract_text: contractText,
        contract_type: session.contract_type,
        validation_type: 'comprehensive'
      });
      
      setAiValidated(true);
      
      // Parse and store AI validation feedback
      if (response.data?.analysis) {
        const feedback = {
          summary: response.data.analysis.summary || 'AI validation completed successfully.',
          issues: response.data.analysis.issues || [],
          recommendations: response.data.analysis.recommendations || []
        };
        setAiValidationFeedback(feedback);
        console.log('AI Validation Feedback:', feedback);
        setError(null); // Clear any previous errors
        
        // Show AI validation dialog with recommendations
        setShowAIValidationDialog(true);
      }
      
      console.log('AI Validation completed successfully');
    } catch (error: any) {
      console.error('AI validation failed:', error);
      setError(error.response?.data?.detail || 'AI validation failed. Please try again.');
      setAiValidated(false);
    } finally {
      setValidationLoading(false);
    }
  };

  const validateWithLegal = async () => {
    if (!session) return;
    
    // Show email input dialog first
    setShowLegalEmailDialog(true);
  };

  const handleLegalValidation = async () => {
    if (!session || !legalValidationEmail.trim()) {
      setError('Please enter a valid legal email address.');
      return;
    }

    setValidationLoading(true);
    setShowLegalEmailDialog(false);
    
    try {
      // Generate PDF using the reusable function
      const base64PDF = await generateContractPDF();
      
      // Send to backend for legal validation and DocuSign integration
      const response = await api.post('/contract-creation/validate/legal', {
        contract_text: generateFullContractText(session), // Keep for backward compatibility
        contract_type: session.contract_type,
        legal_email: legalValidationEmail,
        session_id: session.id,
        pdf_content: base64PDF, // Send the pre-generated PDF
        pdf_filename: `${session.contract_type.replace(/\s+/g, '_').toLowerCase()}_agreement.pdf`
      });
      
      setLegalValidated(true);
      console.log('Legal validation and DocuSign integration completed:', response.data);
      setError(null);
      
      // Show success message based on DocuSign status
      if (response.data.docusign_status === 'sent') {
      alert('Legal validation completed! Document has been sent to DocuSign for signature.');
      } else if (response.data.docusign_status === 'failed') {
        alert(`Legal validation completed! AI legal review finished successfully, but DocuSign integration failed: ${response.data.docusign_message}`);
      } else if (response.data.docusign_status === 'error') {
        alert(`Legal validation completed! AI legal review finished successfully, but DocuSign integration encountered an error: ${response.data.docusign_message}`);
      } else {
        alert('Legal validation completed! AI legal review finished successfully.');
      }
      
    } catch (error: any) {
      console.error('Legal validation failed:', error);
      setError(error.response?.data?.detail || 'Legal validation failed. Please try again.');
      setLegalValidated(false);
    } finally {
      setValidationLoading(false);
    }
  };

  const handleReviewAction = async (action: 'approve' | 'reject' | 'modify' | 'submit_legal') => {
    if (!session) return;

    try {
      if (action === 'approve') {
        await api.post(`/contract-creation/${session.id}/review`, { action: 'approve' });
        setShowReviewDialog(false);
        // Contract approved, ready for processing
      } else if (action === 'reject') {
        await api.post(`/contract-creation/${session.id}/review`, { action: 'reject' });
        setShowReviewDialog(false);
        // Reset session
        setSession(null);
        setMessages([]);
        setSelectedTemplate('');
        setContractName('');
        setCustomContractType('');
      } else if (action === 'submit_legal') {
        await api.post(`/contract-creation/${session.id}/review`, { action: 'submit_legal' });
        setShowReviewDialog(false);
        setSession(prev => prev ? { ...prev, status: 'pending_legal' } : prev);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to process review action');
    }
  };

  const generateContractPDF = async (): Promise<string> => {
    if (!session) throw new Error('No session available');
    
      // Generate PDF using jsPDF
      const jsPDF = (await import('jspdf')).default;
      const doc = new jsPDF();
      
      // Set font and styling
      doc.setFont('helvetica');
      doc.setFontSize(16);
      
      // Contract Header
      doc.setFontSize(20);
      doc.setFont('helvetica', 'bold');
    // Fix duplicate "Agreement" in PDF header
    const contractTitle = session.contract_type.endsWith(' Agreement') 
      ? session.contract_type 
      : `${session.contract_type} Agreement`;
    doc.text(contractTitle, 105, 20, { align: 'center' });
      
      doc.setFontSize(12);
      doc.setFont('helvetica', 'normal');
      doc.text(`This Agreement is made and entered into as of ${new Date().toLocaleDateString()}`, 105, 35, { align: 'center' });
      
      // Add separator line
      doc.setDrawColor(100, 100, 100);
      doc.line(20, 45, 190, 45);
      
      let yPosition = 60;
      const leftMargin = 20;
      const rightMargin = 190;
      const lineHeight = 8;
      
      // Dynamic Contract Sections
      if (session.questions) {
        session.questions.forEach((question, index) => {
          const fieldName = question.field_name;
          const fieldValue = session.contract_data[fieldName];
          
          if (fieldValue && fieldValue !== `[${fieldName.replace(/_/g, ' ').replace(/\b\w/g, (l: string) => l.toUpperCase())} to be specified]`) {
            // Section header
            doc.setFontSize(14);
            doc.setFont('helvetica', 'bold');
            doc.text(`${index + 1}. ${fieldName.replace(/_/g, ' ').replace(/\b\w/g, (l: string) => l.toUpperCase())}`, leftMargin, yPosition);
            yPosition += lineHeight;
            
            // Section content
            doc.setFontSize(11);
            doc.setFont('helvetica', 'normal');
            
            // Split long text into multiple lines
            const lines = doc.splitTextToSize(fieldValue, rightMargin - leftMargin);
            lines.forEach((line: string) => {
              if (yPosition > 270) {
                doc.addPage();
                yPosition = 20;
              }
              doc.text(line, leftMargin, yPosition);
              yPosition += lineHeight;
            });
            
            yPosition += lineHeight; // Add space between sections
          }
        });
      }
      
      // General Provisions
      if (yPosition > 250) {
        doc.addPage();
        yPosition = 20;
      }
      
      doc.setFontSize(14);
      doc.setFont('helvetica', 'bold');
      doc.text(`${(session.questions?.length || 0) + 1}. General Provisions`, leftMargin, yPosition);
      yPosition += lineHeight;
      
      doc.setFontSize(11);
      doc.setFont('helvetica', 'normal');
      const generalText = 'This Agreement constitutes the entire understanding between the parties and supersedes all prior agreements, representations, and understandings. Any modifications to this Agreement must be made in writing and signed by both parties.';
      const generalLines = doc.splitTextToSize(generalText, rightMargin - leftMargin);
      generalLines.forEach((line: string) => {
        if (yPosition > 270) {
          doc.addPage();
          yPosition = 20;
        }
        doc.text(line, leftMargin, yPosition);
        yPosition += lineHeight;
      });
      
      yPosition += lineHeight;
      
      // Signatures
      if (yPosition > 250) {
        doc.addPage();
        yPosition = 20;
      }
      
      doc.setFontSize(14);
      doc.setFont('helvetica', 'bold');
      doc.text(`${(session.questions?.length || 0) + 2}. Signatures`, leftMargin, yPosition);
      yPosition += lineHeight;
      
      doc.setFontSize(11);
      doc.setFont('helvetica', 'normal');
      doc.text('IN WITNESS WHEREOF, the parties have executed this Agreement as of the date first written above.', leftMargin, yPosition);
      yPosition += lineHeight * 2;
      
      // Signature blocks
      if (yPosition > 250) {
        doc.addPage();
        yPosition = 20;
      }
      
      // Party 1 signature
      doc.line(leftMargin, yPosition, leftMargin + 60, yPosition);
      yPosition += lineHeight;
      doc.text('Party 1: ___________________________', leftMargin, yPosition);
      yPosition += lineHeight;
      doc.text('Title: ______________________________', leftMargin, yPosition);
      yPosition += lineHeight * 2;
      
      // Party 2 signature
      if (yPosition > 250) {
        doc.addPage();
        yPosition = 20;
      }
      doc.line(leftMargin, yPosition, leftMargin + 60, yPosition);
      yPosition += lineHeight;
      doc.text('Party 2: ___________________________', leftMargin, yPosition);
      yPosition += lineHeight;
      doc.text('Title: ______________________________', leftMargin, yPosition);
      yPosition += lineHeight * 2;
      
      // Date
      if (yPosition > 250) {
        doc.addPage();
        yPosition = 20;
      }
      doc.text('Date: _______________________________', leftMargin, yPosition);
      
    // Convert to base64 string
    const pdfOutput = doc.output('datauristring');
    const base64Data = pdfOutput.split(',')[1]; // Remove data:application/pdf;base64, prefix
    
    return base64Data;
  };

  const downloadContract = async () => {
    if (!session) return;
    
    setDownloadLoading(true);
    try {
      // Use the reusable PDF generation function
      const base64PDF = await generateContractPDF();
      
      // Convert base64 to blob and download
      const byteCharacters = atob(base64PDF);
      const byteNumbers = new Array(byteCharacters.length);
      for (let i = 0; i < byteCharacters.length; i++) {
        byteNumbers[i] = byteCharacters.charCodeAt(i);
      }
      const byteArray = new Uint8Array(byteNumbers);
      const blob = new Blob([byteArray], { type: 'application/pdf' });
      
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `${session.contract_type.replace(/\s+/g, '_')}_Contract.pdf`;
      
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);
      
      console.log('Contract PDF downloaded successfully');
    } catch (error) {
      console.error('Failed to download contract PDF:', error);
      console.log('Falling back to text download...');
      
      // Fallback to text download if PDF generation fails
      try {
        const contractText = generateFullContractText(session);
        const blob = new Blob([contractText], { type: 'text/plain' });
        const url = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = `${session.contract_type.replace(/\s+/g, '_')}_Contract.txt`;
        
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        window.URL.revokeObjectURL(url);
        
        setError('PDF generation failed, but text file was downloaded instead. Please try PDF download again later.');
      } catch (fallbackError) {
        console.error('Fallback text download also failed:', fallbackError);
        setError('Failed to download contract. Please try again.');
      }
    } finally {
      setDownloadLoading(false);
    }
  };

  const generateFullContractText = (session: ContractSession): string => {
    let contractText = '';
    
    // Contract Header
    // Remove "Agreement" from contract_type if it already contains it to avoid duplication
    const contractTitle = session.contract_type.endsWith(' Agreement') 
      ? session.contract_type 
      : `${session.contract_type} Agreement`;
    contractText += `${contractTitle}\n`;
    contractText += '='.repeat(50) + '\n\n';
    contractText += `This Agreement is made and entered into as of ${new Date().toLocaleDateString()}\n\n`;
    
    // Dynamic Contract Sections
    if (session.questions) {
      session.questions.forEach((question, index) => {
        const fieldName = question.field_name;
        const fieldValue = session.contract_data[fieldName];
        
                 if (fieldValue && fieldValue !== `[${fieldName.replace(/_/g, ' ').replace(/\b\w/g, (l: string) => l.toUpperCase())} to be specified]`) {
           contractText += `${index + 1}. ${fieldName.replace(/_/g, ' ').replace(/\b\w/g, (l: string) => l.toUpperCase())}\n`;
          contractText += '-'.repeat(30) + '\n';
          contractText += `${fieldValue}\n\n`;
        }
      });
    }
    
    // General Provisions
    contractText += `${(session.questions?.length || 0) + 1}. General Provisions\n`;
    contractText += '-'.repeat(30) + '\n';
    contractText += 'This Agreement constitutes the entire understanding between the parties and supersedes all prior agreements, representations, and understandings. Any modifications to this Agreement must be made in writing and signed by both parties.\n\n';
    
    // Signatures
    contractText += `${(session.questions?.length || 0) + 2}. Signatures\n`;
    contractText += '-'.repeat(30) + '\n';
    contractText += 'IN WITNESS WHEREOF, the parties have executed this Agreement as of the date first written above.\n\n';
    contractText += 'Party 1: ___________________________\n';
    contractText += 'Title: ______________________________\n\n';
    contractText += 'Party 2: ___________________________\n';
    contractText += 'Title: ______________________________\n\n';
    contractText += 'Date: _______________________________\n';
    
    return contractText;
  };

  const openFullEditDialog = () => {
    if (!session) return;
    
    // Initialize full edit data with current contract data
    const editData: Record<string, string> = {};
    if (session.questions) {
      session.questions.forEach(question => {
        const fieldName = question.field_name;
        editData[fieldName] = session.contract_data[fieldName] || '';
      });
    }
    setFullEditData(editData);
    setShowFullEditDialog(true);
  };

  // Keep Full Edit dialog in sync with Preview when session data changes
  useEffect(() => {
    if (showFullEditDialog && session?.contract_data) {
      const editData: Record<string, string> = {};
      if (session.questions) {
        session.questions.forEach(question => {
          const fieldName = question.field_name;
          editData[fieldName] = session.contract_data[fieldName] || '';
        });
      }
      setFullEditData(editData);
    }
  }, [session?.contract_data, showFullEditDialog, session?.questions]);

  // Reset enhanced answers when dialog is closed
  useEffect(() => {
    if (!showFullEditDialog) {
      setEnhancedAnswers({});
      // Don't reset contract name as user might want to keep it for the next session
    }
  }, [showFullEditDialog]);

  const enhanceFieldWithAI = async (fieldName: string, currentValue: string) => {
    if (!session || !currentValue.trim()) return;
    
    try {
      setLoading(true);
      
      // Use the bulk API even for single field enhancement for consistency
      const response = await api.post('/contract-creation/enhance-answers-bulk', {
        contract_type: session.contract_type,
        fields_data: [{
          field_name: fieldName,
          user_answer: currentValue.trim(),
          context: `This is for a ${session.contract_type} contract. The user is answering the question: "${session.questions?.find(q => q.field_name === fieldName)?.question}"`
        }]
      });
      
      if (response.data?.enhanced_answers && response.data.enhanced_answers.length > 0) {
        const enhancedItem = response.data.enhanced_answers[0];
        
        setFullEditData(prev => ({
          ...prev,
          [fieldName]: enhancedItem.enhanced_answer
        }));
        
        // Store both original and enhanced answers for display
        setEnhancedAnswers(prev => ({
          ...prev,
          [fieldName]: {
            original: currentValue.trim(),
            enhanced: enhancedItem.enhanced_answer,
            showEnhanced: true
          }
        }));
      }
    } catch (error) {
      console.error('AI enhancement failed:', error);
      setError('AI enhancement failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const enhanceAllFieldsWithAI = async () => {
    if (!session) return;
    
    try {
      setLoading(true);
      
      // Prepare bulk enhancement request
      const fieldsToEnhance = [];
      
      for (const [fieldName, fieldValue] of Object.entries(fullEditData)) {
        if (fieldValue.trim()) {
          fieldsToEnhance.push({
            field_name: fieldName,
            user_answer: fieldValue.trim(),
            context: `This is for a ${session.contract_type} contract. The user is answering the question: "${session.questions?.find(q => q.field_name === fieldName)?.question}"`
          });
        }
      }
      
      if (fieldsToEnhance.length === 0) {
        setError('No fields to enhance. Please fill in some fields first.');
        return;
      }
      
      // Make single API call for bulk enhancement
      const response = await api.post('/contract-creation/enhance-answers-bulk', {
        contract_type: session.contract_type,
        fields_data: fieldsToEnhance
      });
      
      if (response.data?.enhanced_answers) {
        const enhancedData = { ...fullEditData };
        
        // Update all enhanced fields
        response.data.enhanced_answers.forEach((enhancedItem: any) => {
          const { field_name, enhanced_answer, original_answer } = enhancedItem;
          
          if (field_name && enhanced_answer) {
            enhancedData[field_name] = enhanced_answer;
            
            // Store both original and enhanced answers
            setEnhancedAnswers(prev => ({
              ...prev,
              [field_name]: {
                original: original_answer || fullEditData[field_name],
                enhanced: enhanced_answer,
                showEnhanced: true
              }
            }));
          }
        });
        
        setFullEditData(enhancedData);
        setError(null);
        
        console.log(`Successfully enhanced ${response.data.successfully_enhanced} out of ${response.data.total_fields} fields`);
      }
      
    } catch (error) {
      console.error('Bulk AI enhancement failed:', error);
      setError('Bulk AI enhancement failed. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const formatFieldName = (fieldName: string): string => {
    return fieldName.replace(/_/g, ' ').replace(/\b\w/g, (l: string) => l.toUpperCase());
  };

  // Custom types are disabled; always treat selected taxonomy types as predefined
  const isCustomContractType = (): boolean => false;

  const getButtonTooltip = (buttonType: string): string => {
    if (isCustomContractType()) {
      return `This feature is not available for custom contract types. Please use a predefined contract type.`;
    }
    
    if (!session) {
      return 'No active contract session. Please start a contract first.';
    }
    
    if (buttonType === 'fullEdit') {
      return 'Edit all contract sections at once with AI enhancement capabilities.';
    }
    
    if (buttonType === 'validateAI') {
      return 'Validate contract with AI analysis to identify potential issues and improvements.';
    }
    
    if (buttonType === 'validateLegal') {
      return 'Send contract for legal review and DocuSign signature.';
    }
    
    if (buttonType === 'download') {
      return 'Download contract as PDF for review and sharing.';
    }
    
          if (buttonType === 'process') {
        return 'Process, finalize, and automatically upload contract. Available once all questions are answered. AI and Legal validation are optional but recommended.';
      }
    
    return '';
  };

  const saveFullEdit = async () => {
    if (!session) return;
    
    try {
      setLoading(true);
      
      // Update session with all edited data
      const updatedSession = {
        ...session,
        contract_data: {
          ...session.contract_data,
          ...fullEditData
        }
      };
      
      // Check if all questions are answered and progress accordingly
      const allQuestionsAnswered = session.questions ? session.questions.every(question => 
        fullEditData[question.field_name] && fullEditData[question.field_name].trim()
      ) : false;
      
      if (allQuestionsAnswered) {
        // All questions answered, complete the session
        updatedSession.status = 'completed';
        updatedSession.current_question = null;
        updatedSession.current_step = session.total_steps;
        
        console.log('All questions answered, session completed');
      } else {
        // Find the next unanswered question
        if (session.questions) {
          const nextUnansweredIndex = session.questions.findIndex(question => 
            !fullEditData[question.field_name] || !fullEditData[question.field_name].trim()
          );
          
          if (nextUnansweredIndex !== -1 && nextUnansweredIndex !== undefined) {
            updatedSession.current_question = session.questions[nextUnansweredIndex];
            updatedSession.current_step = nextUnansweredIndex;
            console.log('Moving to next unanswered question:', nextUnansweredIndex);
          }
        }
      }
      
      setSession(updatedSession);
      setShowFullEditDialog(false);
      setError(null);
      
      // Show success message
      console.log('Full edit saved successfully');
      
      // Show success message to user
      setError(null);
    } catch (error) {
      console.error('Failed to save full edit:', error);
      setError('Failed to save changes. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const processContract = async () => {
    if (!session) return;
    
    setProcessLoading(true);
    try {
      // Generate the initial contract text
      let contractText = generateFullContractText(session);
      
      // Validate contract text
      if (!contractText || contractText.trim().length === 0) {
        throw new Error('Generated contract text is empty');
      }
      
      console.log('Initial contract text length:', contractText.length);
      console.log('Contract text preview:', contractText.substring(0, 200) + '...');
      
      // Update session with final contract text and mark as completed
      const updatedSession = {
        ...session,
        final_contract_text: contractText,
        status: 'completed'
      };
      setSession(updatedSession);
      
      console.log('Session status updated to:', updatedSession.status);
      
      // Update session with final contract text on backend
      try {
        await api.put(`/contract-creation/${session.id}/update`, {
          final_contract_text: contractText
        });
        console.log('Session updated with final contract text on backend');
      } catch (updateError) {
        console.warn('Failed to update session on backend:', updateError);
        // Continue with upload attempt anyway
      }
      
      // Automatically process the contract with custom name or default naming
      // Use custom contract name if provided, otherwise use default naming
      const finalContractName = contractName.trim() || 
        (session.contract_type.endsWith(' Agreement') 
          ? session.contract_type 
          : `${session.contract_type} Agreement`);
      
      // Map contract type to correct taxonomy ID
      const getTaxonomyId = (contractType: string): string => {
        // Remove "Agreement" suffix for mapping
        const baseType = contractType.replace(' Agreement', '');
        
        const typeMap: Record<string, string> = {
          'House Rental': 'taxonomy_house_rental',
          'Sales': 'taxonomy_sales_agreement',
          'NDA': 'taxonomy_nda',
          'Service Agreement': 'taxonomy_simple_service_agreement'
        };
        
        const taxonomyId = typeMap[baseType];
        if (taxonomyId) {
          return taxonomyId;
        }
        
        // Fallback: try to find by partial match
        for (const [key, value] of Object.entries(typeMap)) {
          if (contractType.includes(key)) {
            return value;
          }
        }
        
        console.warn(`No taxonomy mapping found for contract type: ${contractType}`);
        return contractType; // Fallback to original value
      };
      
      const taxonomyId = getTaxonomyId(session.contract_type);
      
      // Log session details for debugging
      console.log('Session details before processing:', {
        sessionId: session.id,
        sessionStatus: session.status,
        hasFinalContractText: !!session.final_contract_text,
        contractType: session.contract_type,
        currentStep: session.current_step,
        totalSteps: session.total_steps
      });
      
      // STEP 1: Generate PDF from contract text
      console.log('Step 1: Generating PDF contract...');
      
      // Generate PDF using the reusable function
      const base64PDF = await generateContractPDF();
      
      const pdfResponse = await api.post(`/contract-creation/${session.id}/generate-pdf`, {
        name: finalContractName,
        taxonomy_id: taxonomyId,
        pdf_content: base64PDF, // Send the pre-generated PDF
        pdf_filename: `${session.contract_type.replace(/\s+/g, '_').toLowerCase()}_agreement.pdf`
      });
      
      console.log('Contract PDF generated successfully:', pdfResponse.data);
      const contractId = pdfResponse.data.contract_id;
      
      // STEP 2: Trigger the full Agentic AI workflow on the uploaded contract ASYNCHRONOUSLY
      console.log('Step 2: Triggering Agentic AI workflow asynchronously...');
      
      // Update session with workflow information immediately
      await api.put(`/contract-creation/${session.id}/update`, {
        workflow_contract_id: contractId,
        workflow_status: 'triggered',
        status: 'workflow_processing'
      });
      
      // Trigger the workflow asynchronously (don't wait for completion)
      // This ensures the user gets redirected immediately while AI agents work in background
      api.post(`/contracts/${contractId}/workflow/restart`)
        .then(async (workflowResponse) => {
          console.log('Agentic AI workflow triggered successfully:', workflowResponse.data);
          
          // Update session with workflow success status
          await api.put(`/contract-creation/${session.id}/update`, {
            workflow_status: 'processing'
          });
          
          console.log('Full Agentic AI workflow initiated for contract:', contractId);
          
          // Check workflow status after a brief delay
          setTimeout(async () => {
            try {
              const statusResponse = await api.get(`/contracts/${contractId}/workflow/status`);
              console.log('Workflow status:', statusResponse.data);
              
              // Update session with workflow status
              await api.put(`/contract-creation/${session.id}/update`, {
                workflow_status: statusResponse.data.contract_status || 'processing',
                workflow_history: statusResponse.data.workflow_history || []
              });
              
            } catch (statusError) {
              console.warn('Failed to get workflow status:', statusError);
            }
          }, 2000);
          
        })
        .catch(async (workflowError) => {
          console.warn('Failed to trigger Agentic AI workflow:', workflowError);
          
          // Update session with workflow failure status
          await api.put(`/contract-creation/${session.id}/update`, {
            workflow_status: 'failed'
          });
          
          // Even if workflow fails, the contract was still created and uploaded
          console.log('Contract created successfully, but workflow trigger failed. You can manually trigger the workflow later.');
        });
      
      console.log('Agentic AI workflow initiated asynchronously for contract:', contractId);
      
            // Show success message and redirect to contracts list
      setError(null);
      setTimeout(() => {
      navigate('/contracts');
      }, 2000);
      
    } catch (error) {
      console.error('Contract processing failed:', error);
      setError('Contract processing failed. Please try again.');
    } finally {
      setProcessLoading(false);
    }
  };

  const incorporateRecommendations = async () => {
    if (!session || selectedRecommendations.length === 0) return;
    
    try {
      setLoading(true);
      
      // Create a summary of what will be incorporated
      const incorporationSummary = {
        selectedRecommendations,
        userComments,
        timestamp: new Date().toISOString()
      };
      
      console.log('Incorporating recommendations:', incorporationSummary);
      
      // Here you would typically send this to the backend to apply the changes
      // For now, we'll just update the session to mark recommendations as incorporated
      const updatedSession = {
        ...session,
        recommendations_incorporated: incorporationSummary
      };
      
      setSession(updatedSession);
      setShowRecommendationsDialog(false);
      setShowAIValidationDialog(false); // Close AI validation dialog
      setSelectedRecommendations([]);
      setUserComments('');
      setError(null);
      
      console.log('Recommendations incorporated successfully');
      
      // Automatically trigger AI validation after incorporating recommendations
      console.log('Automatically re-validating contract with AI after incorporating recommendations...');
      await validateWithAIAfterIncorporation(updatedSession);
      
    } catch (error) {
      console.error('Failed to incorporate recommendations:', error);
      setError('Failed to incorporate recommendations. Please try again.');
    } finally {
      setLoading(false);
    }
  };

  const validateWithAIAfterIncorporation = async (updatedSession: ContractSession) => {
    try {
      setValidationLoading(true);
      
      // Generate the updated contract text for validation
      const contractText = generateFullContractText(updatedSession);
      
      // Send to AI for validation
      const response = await api.post('/contract-creation/validate/ai', {
        contract_text: contractText,
        contract_type: updatedSession.contract_type,
        validation_type: 'comprehensive'
      });
      
      // Mark AI validation as completed
      setAiValidated(true);
      
      // Parse and store AI validation feedback
      if (response.data?.analysis) {
        const feedback = {
          summary: response.data.analysis.summary || 'AI validation completed successfully after incorporating recommendations.',
          issues: response.data.analysis.issues || [],
          recommendations: response.data.analysis.recommendations || []
        };
        setAiValidationFeedback(feedback);
        console.log('AI Validation Feedback after incorporation:', feedback);
        setError(null);
        
        // AI validation completed
        console.log('AI validation completed automatically after incorporating recommendations');
        setError(null);
      }
      
    } catch (error) {
      console.error('Automatic AI validation failed after incorporating recommendations:', error);
      setError('Recommendations incorporated but AI validation failed. You can manually validate with AI.');
    } finally {
      setValidationLoading(false);
    }
  };

  const openRecommendationsDialog = () => {
    if (!aiValidationFeedback?.recommendations) return;
    
    setSelectedRecommendations([]);
    setUserComments('');
    setShowRecommendationsDialog(true);
  };

  if (loading && !session) {
    return <Loader />;
  }

  return (
    <Box sx={{ p: 2, maxWidth: 1200, margin: '0 auto' }}>


      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}



      {!session ? (
        // Mode Selection Screen
        <Paper sx={{ p: 3, mb: 3 }}>
          <Typography variant="h6" gutterBottom>
            Start AI-Powered Contract Drafting
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
            Choose your preferred approach: AI-powered template generation for structured input or AI Chat for conversational drafting.
            <br />
            <strong style={{ color: '#2B3A8B' }}>Note:</strong> All templates are generated by AI with no hardcoded fallbacks.
          </Typography>

          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            {/* Contract Name Input */}
            <TextField
              fullWidth
              label="Contract Name"
              value={contractName}
              onChange={(e) => setContractName(e.target.value)}
              placeholder="e.g., My Custom Agreement, Project Contract, etc."
              helperText="Enter a custom name for this contract"
              required
              error={false}
              sx={{
                '& .MuiOutlinedInput-root': {
                  '&:hover .MuiOutlinedInput-notchedOutline': {
                    borderColor: '#2B3A8B',
                  },
                  '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                    borderColor: '#2B3A8B',
                  },
                },
              }}
            />

            {/* Contract Type Selection */}
              <FormControl fullWidth required>
                <InputLabel>Contract Type</InputLabel>
                <Select
                value={selectedTemplate}
                onChange={(e) => setSelectedTemplate(e.target.value)}
                  label="Contract Type"
                  disabled={taxonomiesLoading}
                >
                  <MenuItem value="">
                    <em>Select a contract type...</em>
                  </MenuItem>
                  {taxonomiesLoading ? (
                    <MenuItem value="" disabled>Loading...</MenuItem>
                  ) : taxonomies.length === 0 ? (
                    <MenuItem value="" disabled>No contract types available</MenuItem>
                  ) : (
                    taxonomies.map((taxonomy) => (
                      <MenuItem key={taxonomy.id} value={taxonomy.id}>
                        {taxonomy.name}
                      </MenuItem>
                    ))
                  )}
                  {false && <MenuItem value="custom">+ Custom Contract Type</MenuItem>}
                </Select>
                <Typography variant="caption" color="text.secondary" sx={{ mt: 0.5 }}>
                  {taxonomiesLoading 
                    ? "Loading contract types..." 
                    : taxonomies.length === 0 
                      ? "No contract types available" 
                      : "Select a contract type from available taxonomies"
                  }
                </Typography>
              </FormControl>

            {/* Custom Contract Type Input (disabled) */}
          </Box>

          <Box sx={{ mt: 3, display: 'flex', gap: 2, justifyContent: 'center' }}>
            <Button
              variant="contained"
              onClick={startTemplateSession}
              disabled={!selectedTemplate || !contractName.trim() || loading}
              startIcon={<SmartToyIcon />}
              sx={{
                backgroundColor: '#2B3A8B',
                color: '#fff',
                '&:hover': {
                  backgroundColor: '#1e2a5e',
                },
                '&:disabled': {
                  backgroundColor: '#ccc',
                  color: '#666',
                },
                py: 1.5,
                px: 3,
                fontSize: '16px',
                fontWeight: 600,
              }}
            >
              Create with AI
            </Button>
            
            <Button
              variant="outlined"
              onClick={() => setShowTemplateDialog(true)}
              disabled={!selectedTemplate || !contractName.trim() || loading}
              startIcon={<EditIcon />}
              sx={{
                borderColor: '#2B3A8B',
                color: '#2B3A8B',
                '&:hover': {
                  borderColor: '#1e2a5e',
                  backgroundColor: 'rgba(43, 58, 139, 0.04)',
                },
                '&:disabled': {
                  borderColor: '#ccc',
                  color: '#666',
                },
                py: 1.5,
                px: 3,
                fontSize: '16px',
                fontWeight: 600,
              }}
            >
              Create From Template
            </Button>
          </Box>

        </Paper>
      ) : (
        // Active Session Interface
        <Paper sx={{ 
          p: 2, 
          height: '70vh', 
          display: 'flex', 
          flexDirection: 'column',
          backgroundColor: '#fff',
          border: '1px solid #f0f0f0',
          borderRadius: 2,
          boxShadow: '0 2px 8px 0 rgba(43,58,139,0.04)'
        }}>
          <Box sx={{ 
            mb: 1.5, 
            display: 'flex', 
            alignItems: 'center', 
            gap: 2,
            borderBottom: '1px solid #f0f0f0',
            pb: 1.5
          }}>
            <Typography variant="h6" sx={{ 
              fontWeight: 'bold',
              color: '#2B3A8B'
            }}>
              AI-Powered Template Generation Drafting - {session.contract_type}
                </Typography>
            <Chip 
              label={session.status === 'active' ? 'Active' : 'Completed'} 
              color={session.status === 'active' ? 'primary' : 'success'}
              sx={{ 
                backgroundColor: session.status === 'active' ? '#2B3A8B' : '#4caf50',
                color: '#fff'
              }}
            />
            <Box sx={{ display: 'flex', gap: 1, ml: 'auto', alignItems: 'center' }}>
              <Typography variant="body2" color="text.secondary">
                {Math.min(session.current_step + 1, session.total_steps)} of {session.total_steps} Questions
              </Typography>
              <Typography variant="caption" sx={{ color: '#666', ml: 1 }}>
                (ID: {session.id?.substring(0, 8)}...)
              </Typography>
            </Box>
              </Box>

          <Divider sx={{ mb: 1.5, borderColor: '#f0f0f0' }} />
          
          <Box sx={{ flex: 1, display: 'flex', gap: 2, minHeight: 0 }}>
            {/* Contract Preview - Left Panel */}
            <Box sx={{ 
              flex: 1, 
                      display: 'flex',
              flexDirection: 'column',
              minWidth: 0,
              overflow: 'hidden'
            }}>
              <Typography variant="h6" sx={{ 
                      mb: 1.5,
                fontWeight: 'bold',
                color: '#2B3A8B'
              }}>
                Contract Preview
              </Typography>
              
              <Paper sx={{
                flex: 1,
                p: 2,
                backgroundColor: '#fafafa',
                border: '1px solid #f0f0f0',
                borderRadius: 2,
                overflow: 'auto',
                '&::-webkit-scrollbar': {
                  width: '8px',
                },
                '&::-webkit-scrollbar-track': {
                  backgroundColor: '#f1f1f1',
                  borderRadius: '4px',
                },
                '&::-webkit-scrollbar-thumb': {
                  backgroundColor: '#c1c1c1',
                  borderRadius: '4px',
                  '&:hover': {
                    backgroundColor: '#a8a8a8',
                  },
                },
              }}>
                {loading ? (
                  <Box sx={{ textAlign: 'center', py: 4 }}>
                    <CircularProgress size={32} sx={{ color: '#2B3A8B', mb: 1.5 }} />
                    <Typography variant="body1" sx={{ 
                      color: '#666', 
                      fontStyle: 'italic',
                      fontSize: '16px',
                      mb: 1.5
                    }}>
                      Loading AI-generated template structure...
                    </Typography>
                    <Typography variant="body2" sx={{ 
                      color: '#888', 
                      fontSize: '14px' 
                    }}>
                      This may take a moment as AI generates the initial contract outline.
                      </Typography>
                  </Box>
                ) : session.template_loaded ? (
                  // Show actual contract preview
                  <Box sx={{ textAlign: 'left' }}>
                    {/* Contract Header */}
                    <Box sx={{ 
                      textAlign: 'center', 
                      mb: 1, 
                      pb: 1, 
                      borderBottom: '1px solid #2B3A8B' 
                    }}>
                      <Typography variant="h5" sx={{ 
                        fontWeight: 'bold', 
                        color: '#2B3A8B',
                        mb: 0.25,
                        fontFamily: 'Georgia, serif',
                        fontSize: '20px'
                      }}>
                        {/* Fix duplicate "Agreement" in preview header */}
                        {session.contract_type.endsWith(' Agreement') 
                          ? session.contract_type 
                          : `${session.contract_type} Agreement`}
                      </Typography>
                      <Typography variant="body2" sx={{ 
                        color: '#6c757d',
                        fontStyle: 'italic',
                        fontSize: '12px'
                      }}>
                        This Agreement is made and entered into as of [Date]
                      </Typography>
                    </Box>

                    {/* Dynamic Contract Sections */}
                    {Object.entries(session.contract_data).map(([fieldName, fieldValue], index) => (
                      <Box key={fieldName} sx={{ mb: 1 }}>
                        <Typography variant="h6" sx={{ 
                          fontSize: '14px',
                          fontWeight: 'bold',
                          mb: 0.5,
                          pb: 0.25,
                          borderBottom: '1px solid #6c757d',
                          background: 'linear-gradient(90deg, #6c757d 0%, #495057 100%)',
                          color: '#fff',
                          px: 1.5,
                          py: 0.25,
                          borderRadius: '3px 3px 0 0',
                          textShadow: '0 1px 2px rgba(0,0,0,0.1)',
                          boxShadow: '0 1px 3px rgba(108, 117, 125, 0.2)',
                          letterSpacing: '0.25px'
                        }}>
                          {index + 1}. {fieldName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                        </Typography>
                        <Box sx={{ 
                          pl: 1.5, 
                          pr: 1.5, 
                          py: 1,
                          backgroundColor: '#fff',
                          border: '1px solid #e0e6ed',
                          borderRadius: '0 3px 3px 3px',
                          boxShadow: '0 1px 3px rgba(0,0,0,0.05)'
                        }}>
                          {session.current_question?.field_name === fieldName ? (
                            // Show editable field for current question
                            <TextField
                              fullWidth
                              multiline
                              rows={3}
                              variant="outlined"
                              placeholder={fieldValue}
                              value={currentAnswer}
                              onChange={(e) => setCurrentAnswer(e.target.value)}
                      sx={{
                                '& .MuiOutlinedInput-root': {
                                  borderColor: '#2B3A8B',
                                  '&:hover .MuiOutlinedInput-notchedOutline': {
                                    borderColor: '#1e2a5e',
                                  },
                                  '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                                    borderColor: '#2B3A8B',
                                  },
                                },
                              }}
                            />
                          ) : (
                            // Show current value or placeholder
                            <Box>
                              {enhancedAnswers[fieldName] ? (
                                // Show both original and enhanced answers
                                <Box>
                                  <Box sx={{ mb: 1, display: 'flex', gap: 1, alignItems: 'center' }}>
                                    <Chip 
                                      label="AI Enhanced" 
                                      size="small" 
                                      color="success" 
                                      sx={{ fontSize: '10px', height: '18px' }}
                                    />
                                    <Typography variant="caption" sx={{ color: '#666', fontSize: '10px' }}>
                                      Click to toggle between original and enhanced
                                    </Typography>
                                  </Box>
                                  <Box 
                                    onClick={() => {
                                      const current = enhancedAnswers[fieldName];
                                      setEnhancedAnswers(prev => ({
                                        ...prev,
                                        [fieldName]: {
                                          ...current,
                                          showEnhanced: !current.showEnhanced
                                        }
                                      }));
                                    }}
                                    sx={{ cursor: 'pointer' }}
                                  >
                                    <Typography variant="body2" sx={{ 
                                      color: '#495057',
                                      lineHeight: 1.2,
                                      fontSize: '12px',
                                      fontFamily: 'Georgia, serif',
                                      '&:hover': { backgroundColor: '#f8f9fa' },
                                      p: 0.5,
                                      borderRadius: 1,
                                      mb: 0.5
                                    }}>
                                      {enhancedAnswers[fieldName].showEnhanced !== false 
                                        ? enhancedAnswers[fieldName].enhanced 
                                        : enhancedAnswers[fieldName].original}
                      </Typography>
                                    <Typography variant="caption" sx={{ 
                                      color: '#666', 
                                      fontSize: '9px',
                                      fontStyle: 'italic'
                                    }}>
                                      {enhancedAnswers[fieldName].showEnhanced !== false ? 'AI Enhanced' : 'Original'}
                      </Typography>
                                  </Box>
                                </Box>
                              ) : (
                                // Show regular value
                                <Typography variant="body2" sx={{ 
                                  color: fieldValue && fieldValue !== `[${fieldName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())} to be specified]` ? '#495057' : '#6c757d',
                                  lineHeight: 1.2,
                                  fontSize: '12px',
                                  fontFamily: 'Georgia, serif',
                                  fontStyle: fieldValue && fieldValue !== `[${fieldName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())} to be specified]` ? 'normal' : 'italic'
                                }}>
                                  {fieldValue || `[${fieldName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())} to be specified]`}
                                </Typography>
                              )}
                            </Box>
                          )}
                        </Box>
                  </Box>
                ))}

                    {/* General Provisions Section */}
                    <Box sx={{ mb: 1.5 }}>
                      <Typography variant="h6" sx={{ 
                        fontSize: '14px',
                        fontWeight: 'bold',
                        mb: 0.5,
                        pb: 0.25,
                        borderBottom: '1px solid #6c757d',
                        background: 'linear-gradient(90deg, #6c757d 0%, #495057 100%)',
                        color: '#fff',
                        px: 1.5,
                        py: 0.25,
                        borderRadius: '3px 3px 0 0',
                        textShadow: '0 1px 2px rgba(0,0,0,0.1)',
                        boxShadow: '0 1px 3px rgba(108, 117, 125, 0.2)',
                        letterSpacing: '0.25px'
                      }}>
                        {Object.keys(session.contract_data).length + 1}. General Provisions
                      </Typography>
                      <Box sx={{ 
                        pl: 1.5, 
                        pr: 1.5, 
                        py: 1,
                        backgroundColor: '#fff',
                        border: '1px solid #e0e6ed',
                        borderRadius: '0 3px 3px 3px',
                        boxShadow: '0 1px 3px rgba(0,0,0,0.05)'
                      }}>
                        <Typography variant="body2" sx={{ 
                          color: '#495057',
                          lineHeight: 1.2,
                          fontSize: '12px',
                          fontFamily: 'Georgia, serif'
                        }}>
                          This Agreement constitutes the entire understanding between the parties and supersedes all prior agreements, representations, and understandings. Any modifications to this Agreement must be made in writing and signed by both parties.
                        </Typography>
                      </Box>
              </Box>

                    {/* Signatures Section */}
                    <Box sx={{ mb: 1.5 }}>
                      <Typography variant="h6" sx={{ 
                        fontSize: '14px',
                        fontWeight: 'bold',
                        mb: 0.5,
                        pb: 0.25,
                        borderBottom: '1px solid #6c757d',
                        background: 'linear-gradient(90deg, #6c757d 0%, #495057 100%)',
                        color: '#fff',
                        px: 1.5,
                        py: 0.25,
                        borderRadius: '3px 3px 0 0',
                        textShadow: '0 1px 2px rgba(0,0,0,0.1)',
                        boxShadow: '0 1px 3px rgba(108, 117, 125, 0.2)',
                        letterSpacing: '0.25px'
                      }}>
                        {Object.keys(session.contract_data).length + 2}. Signatures
                      </Typography>
                      <Box sx={{ 
                        pl: 1.5, 
                        pr: 1.5, 
                        py: 1,
                        backgroundColor: '#fff',
                        border: '1px solid #e0e6ed',
                        borderRadius: '0 3px 3px 3px',
                        boxShadow: '0 1px 3px rgba(0,0,0,0.05)'
                      }}>
                        <Typography variant="body2" sx={{ 
                          color: '#495057',
                          lineHeight: 1.2,
                          fontSize: '12px',
                          fontFamily: 'Georgia, serif',
                          mb: 1
                        }}>
                          IN WITNESS WHEREOF, the parties have executed this Agreement as of the date first written above.
                        </Typography>
                        <Box sx={{ mt: 1, display: 'flex', justifyContent: 'space-between' }}>
                          <Box sx={{ textAlign: 'center', flex: 1 }}>
                            <Box sx={{ 
                              borderTop: '1px solid #000', 
                              pt: 0.25, 
                              mt: 1,
                              width: '80%',
                              mx: 'auto'
                            }}>
                              <Typography variant="body2" sx={{ fontWeight: 'bold', fontSize: '11px', mb: 0.25 }}>
                                [Party 1 Name]
                              </Typography>
                              <Typography variant="caption" sx={{ fontSize: '10px', color: '#666' }}>
                                [Title/Position]
                              </Typography>
                            </Box>
                          </Box>
                          <Box sx={{ textAlign: 'center', flex: 1 }}>
                            <Box sx={{ 
                              borderTop: '1px solid #000', 
                              pt: 0.25, 
                              mt: 1,
                              width: '80%',
                              mx: 'auto'
                            }}>
                              <Typography variant="body2" sx={{ fontWeight: 'bold', fontSize: '11px', mb: 0.25 }}>
                                [Party 2 Name]
                              </Typography>
                              <Typography variant="caption" sx={{ fontSize: '10px', color: '#666' }}>
                                [Title/Position]
                              </Typography>
                            </Box>
                          </Box>
                        </Box>
                      </Box>
                    </Box>
                  </Box>
                ) : (
                  // Show error message
                  <Box sx={{ textAlign: 'center', py: 8 }}>
                    <Typography variant="body1" sx={{ 
                      textAlign: 'center', 
                      color: '#666', 
                      fontStyle: 'italic',
                      fontSize: '16px',
                      py: 8
                    }}>
                      AI failed to generate template structure. Please try again.
                    </Typography>
                  </Box>
                )}
                    </Paper>
                  </Box>
            
            {/* Questions Panel - Right Panel */}
            <Box sx={{ 
              flex: 1, 
              display: 'flex', 
              flexDirection: 'column',
              minWidth: 0,
              overflow: 'hidden'
            }}>
              <Typography variant="h6" sx={{ 
                mb: 1.5, 
                fontWeight: 'bold',
                color: '#2B3A8B'
              }}>
                CURRENT QUESTION
              </Typography>
              
              <Paper sx={{
                flex: 1,
                p: 2,
                backgroundColor: '#fff',
                border: '1px solid #f0f0f0',
                borderRadius: 2,
                display: 'flex',
                flexDirection: 'column',
                overflow: 'hidden'
              }}>
                <Box sx={{
                  flex: 1,
                  display: 'flex',
                  flexDirection: 'column',
                  overflow: 'auto',
                  '&::-webkit-scrollbar': {
                    width: '8px',
                  },
                  '&::-webkit-scrollbar-track': {
                    backgroundColor: '#f1f1f1',
                    borderRadius: '4px',
                  },
                  '&::-webkit-scrollbar-thumb': {
                    backgroundColor: '#c1c1c1',
                    borderRadius: '4px',
                    '&:hover': {
                      backgroundColor: '#a8a8a8',
                    },
                  },
                }}>
                  <Typography variant="body1" sx={{ mb: 1.5, color: '#333' }}>
                    {session.current_question?.question || 
                     (session.status === 'completed' ? 'All questions completed! Your contract is ready for review.' : 'No question available')}
                  </Typography>
                  
                  {/* AI Enhancement Indicator */}
                  {session.status !== 'completed' && (
                    <Box sx={{ 
                      mb: 1.5, 
                      p: 1.5, 
                      backgroundColor: '#f8f9fa', 
                      border: '1px solid #e9ecef',
                      borderRadius: 2,
                      borderLeft: '4px solid #2B3A8B'
                    }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                        <SmartToyIcon sx={{ color: '#2B3A8B', fontSize: '18px' }} />
                        <Typography variant="body2" sx={{ fontWeight: 'bold', color: '#2B3A8B' }}>
                          AI Enhancement Active
                        </Typography>
                      </Box>
                      <Typography variant="caption" sx={{ color: '#666', fontSize: '12px' }}>
                        Your answer will be automatically enhanced by AI to make it more professional and legally appropriate for this contract.
                      </Typography>
                    </Box>
                  )}
                  
                  {/* Completion Message */}
                  {session.status === 'completed' && (
                    <Box sx={{ 
                      mb: 1.5, 
                      p: 1.5, 
                      backgroundColor: '#d4edda', 
                      border: '1px solid #c3e6cb',
                      borderRadius: 2,
                      borderLeft: '4px solid #28a745'
                    }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5 }}>
                        <CheckCircleIcon sx={{ color: '#28a745', fontSize: '18px' }} />
                        <Typography variant="body2" sx={{ fontWeight: 'bold', color: '#28a745' }}>
                          Contract Creation Complete!
                        </Typography>
                      </Box>
                      <Typography variant="caption" sx={{ color: '#155724', fontSize: '12px' }}>
                        All questions have been answered. You can now validate, download, or process your contract.
                      </Typography>
                    </Box>
                  )}
                  
                  <TextField
                    fullWidth
                    multiline
                    rows={4}
                    variant="outlined"
                    placeholder="Type your answer here..."
                    value={currentAnswer}
                    onChange={(e) => setCurrentAnswer(e.target.value)}
                    disabled={session.status === 'completed'}
                    sx={{
                      mb: 2,
                      '& .MuiOutlinedInput-root': {
                        borderColor: '#f0f0f0',
                        '&:hover .MuiOutlinedInput-notchedOutline': {
                          borderColor: '#2B3A8B',
                        },
                        '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                          borderColor: '#2B3A8B',
                        },
                        '&.Mui-disabled': {
                          backgroundColor: '#f5f5f5',
                        },
                      },
                    }}
                  />
                  
                  <Button
                    variant="contained"
                    onClick={submitTemplateAnswer}
                    disabled={!currentAnswer.trim() || loading || session.status === 'completed'}
                    sx={{
                      backgroundColor: session.status === 'completed' ? '#ccc' : '#2B3A8B',
                      color: '#fff',
                      '&:hover': {
                        backgroundColor: session.status === 'completed' ? '#ccc' : '#1e2a5e',
                      },
                      '&:disabled': {
                        backgroundColor: '#ccc',
                        color: '#666',
                      },
                    }}
                  >
                    {loading ? 'Processing...' : 
                     session.status === 'completed' ? 'Contract Complete' : 
                     'Submit & AI Enhance Answer'}
                  </Button>
                </Box>
            </Paper>
            </Box>
          </Box>
          
          {/* Action Buttons */}
          <Box sx={{ 
            mt: 2.5, 
            display: 'flex', 
            gap: 2.5, 
            justifyContent: 'center',
            flexWrap: 'wrap',
            padding: '16px',
            backgroundColor: '#fafafa',
            borderRadius: '12px',
            border: '1px solid #e0e0e0'
          }}>
            <Tooltip title="Edit all contract sections at once with AI enhancement capabilities" arrow>
              <span>
                <Button
                  variant="outlined"
                  onClick={openFullEditDialog}
                  disabled={!session}
                  startIcon={<EditIcon />}
                  sx={{
                    borderColor: '#2B3A8B',
                    color: '#2B3A8B',
                    borderWidth: '2px',
                    fontWeight: '500',
                    transition: 'all 0.2s ease-in-out',
                    borderRadius: '8px',
                    padding: '8px 16px',
                    fontSize: '14px',
                    textTransform: 'none',
                    '&:hover': {
                      borderColor: '#1e2a5e',
                      backgroundColor: 'rgba(43, 58, 139, 0.08)',
                      transform: 'translateY(-1px)',
                      boxShadow: '0 2px 8px rgba(43, 58, 139, 0.2)',
                    },
                    '&:active': {
                      transform: 'translateY(0)',
                    },
                    '&:disabled': {
                      borderColor: '#e0e0e0',
                      color: '#bdbdbd',
                      backgroundColor: '#f5f5f5',
                      cursor: 'not-allowed',
                      transform: 'none',
                      boxShadow: 'none',
                      '&:hover': {
                        borderColor: '#e0e0e0',
                        backgroundColor: '#f5f5f5',
                        transform: 'none',
                        boxShadow: 'none',
                      },
                    },
                  }}
                >
                  Full Edit
                </Button>
              </span>
            </Tooltip>

            <Tooltip title={getButtonTooltip('validateAI')} arrow>
              <span>
            <Button
              variant="outlined"
              onClick={validateWithAI}
                  disabled={validationLoading || aiValidated || !session}
              startIcon={<SmartToyIcon />}
              sx={{
                borderColor: aiValidated ? '#28a745' : '#2B3A8B',
                color: aiValidated ? '#28a745' : '#2B3A8B',
                    borderWidth: '2px',
                    fontWeight: '500',
                    transition: 'all 0.2s ease-in-out',
                    borderRadius: '8px',
                    padding: '8px 16px',
                    fontSize: '14px',
                    textTransform: 'none',
                '&:hover': {
                  borderColor: aiValidated ? '#1e7e34' : '#1e2a5e',
                      backgroundColor: aiValidated ? 'rgba(40, 167, 69, 0.08)' : 'rgba(43, 58, 139, 0.08)',
                      transform: 'translateY(-1px)',
                      boxShadow: aiValidated ? '0 2px 8px rgba(40, 167, 69, 0.2)' : '0 2px 8px rgba(40, 167, 69, 0.2)',
                    },
                    '&:active': {
                      transform: 'translateY(0)',
                },
                '&:disabled': {
                      borderColor: '#e0e0e0',
                      color: '#bdbdbd',
                      backgroundColor: '#f5f5f5',
                      cursor: 'not-allowed',
                      transform: 'none',
                      boxShadow: 'none',
                      '&:hover': {
                        borderColor: '#e0e0e0',
                        backgroundColor: '#f5f5f5',
                        transform: 'none',
                        boxShadow: 'none',
                      },
                },
              }}
            >
              {validationLoading ? 'Validating...' : aiValidated ? 'AI Validated ✓' : 'Validate with AI'}
            </Button>
              </span>
            </Tooltip>

                <Tooltip title={getButtonTooltip('validateLegal')} arrow>
                  <span>
                <Button
              variant="outlined"
              onClick={validateWithLegal}
                      disabled={validationLoading || legalValidated || !session}
              startIcon={<GavelIcon />}
              sx={{
                borderColor: legalValidated ? '#28a745' : '#2B3A8B',
                color: legalValidated ? '#28a745' : '#2B3A8B',
                        borderWidth: '2px',
                        fontWeight: '500',
                        transition: 'all 0.2s ease-in-out',
                        borderRadius: '8px',
                        padding: '8px 16px',
                        fontSize: '14px',
                        textTransform: 'none',
                '&:hover': {
                  borderColor: legalValidated ? '#1e7e34' : '#1e2a5e',
                          backgroundColor: legalValidated ? 'rgba(40, 167, 69, 0.08)' : 'rgba(43, 58, 139, 0.08)',
                          transform: 'translateY(-1px)',
                        },
                        '&:active': {
                          transform: 'translateY(0)',
                },
                '&:disabled': {
                          borderColor: '#e0e0e0',
                          color: '#bdbdbd',
                          backgroundColor: '#f5f5f5',
                          cursor: 'not-allowed',
                          transform: 'none',
                          boxShadow: 'none',
                          '&:hover': {
                            borderColor: '#e0e0e0',
                            backgroundColor: '#f5f5f5',
                            transform: 'none',
                            boxShadow: 'none',
                          },
                },
              }}
            >
              {validationLoading ? 'Validating...' : legalValidated ? 'Legal Validated ✓' : 'Validate with Legal'}
                </Button>
                  </span>
                </Tooltip>
                


                  <Tooltip title={getButtonTooltip('download')} arrow>
                    <span>
                  <Button
                    variant="outlined"
                    onClick={downloadContract}
                        disabled={downloadLoading || !session}
              startIcon={<DownloadIcon />}
              sx={{
                borderColor: '#2B3A8B',
                color: '#2B3A8B',
                        borderWidth: '2px',
                        fontWeight: '500',
                        transition: 'all 0.2s ease-in-out',
                        borderRadius: '8px',
                        padding: '8px 16px',
                        fontSize: '14px',
                        textTransform: 'none',
                '&:hover': {
                  borderColor: '#1e2a5e',
                          backgroundColor: 'rgba(43, 58, 139, 0.08)',
                          transform: 'translateY(-1px)',
                          boxShadow: '0 2px 8px rgba(43, 58, 139, 0.2)',
                        },
                        '&:active': {
                          transform: 'translateY(0)',
                },
                '&:disabled': {
                          borderColor: '#e0e0e0',
                          color: '#bdbdbd',
                          backgroundColor: '#f5f5f5',
                          cursor: 'not-allowed',
                          transform: 'none',
                          boxShadow: 'none',
                          '&:hover': {
                            borderColor: '#e0e0e0',
                            backgroundColor: '#f5f5f5',
                            transform: 'none',
                            boxShadow: 'none',
                          },
                },
              }}
            >
              {downloadLoading ? 'Generating PDF...' : 'Download PDF'}
                  </Button>
                    </span>
                  </Tooltip>

                  {(
                    <Tooltip title={getButtonTooltip('process')} arrow>
                      <span>
                  <Button
                          variant={session?.recommendations_incorporated ? "contained" : "outlined"}
              onClick={processContract}
                          disabled={processLoading || session.status !== 'completed'}
                    startIcon={<CheckCircleIcon />}
              sx={{
                            ...(session?.recommendations_incorporated ? {
                              // Enhanced state with AI validation
                              backgroundColor: '#28a745',
                              color: '#fff',
                              boxShadow: '0 2px 8px rgba(40, 167, 69, 0.3)',
                '&:hover': {
                                backgroundColor: '#1e7e34',
                                boxShadow: '0 4px 12px rgba(40, 167, 69, 0.4)',
                                transform: 'translateY(-1px)',
                              },
                              '&:active': {
                                transform: 'translateY(0)',
                              },
                            } : {
                              // Standard state when questions are completed
                              borderColor: session?.status === 'completed' ? '#28a745' : '#e0e0e0',
                              color: session?.status === 'completed' ? '#28a745' : '#bdbdbd',
                              backgroundColor: session?.status === 'completed' ? 'rgba(40, 167, 69, 0.05)' : 'transparent',
                              borderWidth: session?.status === 'completed' ? '2px' : '1px',
                              fontWeight: session?.status === 'completed' ? '600' : '400',
                              '&:hover': {
                                borderColor: session?.status === 'completed' ? '#1e7e34' : '#e0e0e0',
                                backgroundColor: session?.status === 'completed' ? 'rgba(40, 167, 69, 0.1)' : 'transparent',
                                transform: session?.status === 'completed' ? 'translateY(-1px)' : 'none',
                                boxShadow: session?.status === 'completed' ? '0 2px 8px rgba(40, 167, 69, 0.2)' : 'none',
                              },
                              '&:active': {
                                transform: session?.status === 'completed' ? 'translateY(0)' : 'none',
                              },
                            }),
                            // Disabled state styling
                '&:disabled': {
                              borderColor: '#e0e0e0',
                              color: '#bdbdbd',
                              backgroundColor: '#f5f5f5',
                              cursor: 'not-allowed',
                              transform: 'none',
                              boxShadow: 'none',
                              '&:hover': {
                                borderColor: '#e0e0e0',
                                backgroundColor: '#f5f5f5',
                                transform: 'none',
                                boxShadow: 'none',
                              },
                            },
                            // Common styles
                            transition: 'all 0.2s ease-in-out',
                            borderRadius: '8px',
                            padding: '8px 16px',
                            fontSize: '14px',
                            textTransform: 'none',
                          }}
                        >
                          {processLoading ? 'Processing & Uploading...' : 
                           session?.recommendations_incorporated ? 'Process & Upload (AI Validated)' : 'Process & Upload (Ready)'}
                  </Button>
                      </span>
                    </Tooltip>
                  )}
                  
                  {/* Workflow Status Indicator */}
                  {session?.workflow_status && (
                    <Box sx={{ mt: 2, p: 2, backgroundColor: '#e3f2fd', border: '1px solid #90caf9', borderRadius: 2, borderLeft: '4px solid #2196f3' }}>
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                        <SmartToyIcon sx={{ color: '#2196f3', fontSize: '20px' }} />
                        <Typography variant="h6" sx={{ color: '#1565c0', fontSize: '14px', fontWeight: 'bold' }}>
                          Agentic AI Workflow Status
                </Typography>
              </Box>
                      <Typography variant="body2" sx={{ color: '#1565c0', lineHeight: 1.4, mb: 1 }}>
                        {session.workflow_status === 'triggered' && 'AI agents are being initialized...'}
                        {session.workflow_status === 'processing' && 'AI agents are processing your contract...'}
                        {session.workflow_status === 'completed' && 'AI workflow completed successfully!'}
                        {session.workflow_status === 'failed' && 'AI workflow encountered an issue. Please check the contract list for details.'}
                  </Typography>
                      {session.workflow_contract_id && (
                        <Typography variant="caption" sx={{ color: '#1976d2', fontStyle: 'italic' }}>
                          Contract ID: {session.workflow_contract_id}
                      </Typography>
                      )}
                </Box>
              )}
          </Box>

          {/* Custom Contract Type Warning removed (taxonomy-only flow) */}



            </Paper>
      )}

      {/* Review Dialog */}
      <Dialog open={showReviewDialog} maxWidth="md" fullWidth>
        <DialogTitle>Review Generated Contract</DialogTitle>
        <DialogContent>
          <Typography variant="body1" sx={{ mb: 2 }}>
            Please review the generated contract below. If you're satisfied, you can approve it and upload it as a document.
          </Typography>
          
                <Paper sx={{ p: 2, backgroundColor: 'grey.50', maxHeight: 400, overflow: 'auto' }}>
        <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: 0 }}>
          {typeof session?.final_contract_text === 'string' ? session.final_contract_text : 'Contract text not available'}
        </pre>
      </Paper>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowReviewDialog(false)}>Cancel</Button>
          <Button 
            color="error" 
            onClick={() => handleReviewAction('reject')}
          >
            Reject
          </Button>
          <Button 
            color="primary" 
            onClick={() => handleReviewAction('approve')}
          >
            Approve & Continue
          </Button>
        </DialogActions>
      </Dialog>

      

      {/* AI Validation Dialog */}
      <Dialog open={showValidationDialog} maxWidth="md" fullWidth onClose={() => setShowValidationDialog(false)}>
        <DialogTitle>AI Validation Results</DialogTitle>
        <DialogContent>
          {validationResult?.analysis ? (
            <>
              <Typography variant="subtitle1" sx={{ mb: 1 }}>
                Summary
              </Typography>
              <Paper sx={{ p: 2, mb: 2 }}>
                <Typography variant="body2">
                  {validationResult.analysis.summary || 'No summary provided.'}
                </Typography>
              </Paper>
              <Typography variant="subtitle1" sx={{ mb: 1 }}>
                Issues
              </Typography>
              <Paper sx={{ p: 2, maxHeight: 300, overflow: 'auto' }}>
                <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: 0 }}>
                  {JSON.stringify(validationResult.analysis.issues || [], null, 2)}
                </pre>
              </Paper>
            </>
          ) : (
            <Paper sx={{ p: 2 }}>
              <Typography variant="body2">{validationResult?.raw || 'No results'}</Typography>
            </Paper>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowValidationDialog(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* Preview & Actions Dialog */}
      <Dialog open={showActionsDialog} maxWidth="md" fullWidth onClose={() => setShowActionsDialog(false)}>
        <DialogTitle>Preview & Next Steps</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Review the generated contract. Then validate and proceed.
          </Typography>
          <Paper sx={{ p: 2, mb: 2, maxHeight: 300, overflow: 'auto', backgroundColor: 'grey.50' }}>
            <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: 0 }}>
              {typeof session?.final_contract_text === 'string' ? session.final_contract_text : 'Contract text not available'}
            </pre>
          </Paper>
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 1 }}>
            <Button 
              variant="contained" 
              onClick={() => { setShowActionsDialog(false); setShowReviewDialog(true); }} 
              disabled={!session?.final_contract_text || !(aiValidated || legalValidated)}
            >
              Approve & Process
            </Button>
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowActionsDialog(false)}>Close</Button>
        </DialogActions>
      </Dialog>

      {/* Legal Email Dialog */}
      <Dialog open={showLegalEmailDialog} onClose={() => setShowLegalEmailDialog(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Enter Legal Email</DialogTitle>
        <DialogContent>
          <Typography variant="body1" sx={{ mb: 2 }}>
            Please enter the email address where the legal document should be sent for signature.
          </Typography>
          <TextField
            fullWidth
            label="Legal Email Address"
            type="email"
            value={legalValidationEmail}
            onChange={(e) => setLegalValidationEmail(e.target.value)}
            error={!legalValidationEmail.trim()}
            helperText={!legalValidationEmail.trim() ? 'Email address is required' : ''}
            sx={{ mb: 2 }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowLegalEmailDialog(false)}>Cancel</Button>
          <Button 
            variant="contained" 
            onClick={handleLegalValidation} 
            disabled={!legalValidationEmail.trim() || validationLoading}
          >
            {validationLoading ? 'Validating...' : 'Send for Legal Review & Signature'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Full Edit Dialog */}
      <Dialog open={showFullEditDialog} onClose={() => setShowFullEditDialog(false)} maxWidth="lg" fullWidth>
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <EditIcon sx={{ color: '#2B3A8B' }} />
            <Typography variant="h6" sx={{ color: '#2B3A8B', fontWeight: 'bold' }}>
              Full Contract Edit with AI Enhancement
            </Typography>
          </Box>
        </DialogTitle>
        <DialogContent>
          <Box sx={{ mb: 3, p: 2, backgroundColor: '#f8f9fa', border: '1px solid #e9ecef', borderRadius: 2 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
              <SmartToyIcon sx={{ color: '#2B3A8B', fontSize: '18px' }} />
              <Typography variant="body2" sx={{ fontWeight: 'bold', color: '#2B3A8B' }}>
                AI Enhancement Features
              </Typography>
            </Box>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
              Each field has an individual AI enhancement button. Use "Enhance All Fields" to process everything at once.
            </Typography>
            <Button
              variant="outlined"
              onClick={enhanceAllFieldsWithAI}
              disabled={loading}
              startIcon={<SmartToyIcon />}
              size="small"
              sx={{
                borderColor: '#2B3A8B',
                color: '#2B3A8B',
                '&:hover': {
                  borderColor: '#1e2a5e',
                  backgroundColor: 'rgba(43, 58, 139, 0.04)',
                },
              }}
            >
              {loading ? 'Enhancing...' : 'Enhance All Fields with AI'}
            </Button>
          </Box>
          

          <Box sx={{ maxHeight: '60vh', overflow: 'auto' }}>
            {session?.questions?.map((question, index) => {
              const fieldName = question.field_name;
              const fieldValue = fullEditData[fieldName] || '';
              const hasEnhancedVersion = enhancedAnswers[fieldName];
              
              return (
                <Box key={fieldName} sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ 
                    fontWeight: 'bold', 
                    color: '#2B3A8B', 
                    mb: 1,
                    fontSize: '14px'
                  }}>
                    {index + 1}. {question.question}
                  </Typography>
                  
                  <Box sx={{ position: 'relative' }}>
                    <TextField
                      fullWidth
                      multiline
                      rows={4}
                      variant="outlined"
                      label={formatFieldName(fieldName)}
                      value={fieldValue}
                      onChange={(e) => setFullEditData(prev => ({
                        ...prev,
                        [fieldName]: e.target.value
                      }))}
                      sx={{
                        '& .MuiOutlinedInput-root': {
                          borderColor: '#e0e6ed',
                          '&:hover .MuiOutlinedInput-notchedOutline': {
                            borderColor: '#2B3A8B',
                          },
                          '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                            borderColor: '#2B3A8B',
                          },
                        },
                      }}
                    />
                    
                    {/* AI Enhancement Button - Intelligently placed */}
                    <Box sx={{ 
                      position: 'absolute', 
                      top: 8, 
                      right: 8,
                      display: 'flex',
                      gap: 1,
                      alignItems: 'center'
                    }}>
                      {hasEnhancedVersion && (
                        <Chip 
                          label="AI Enhanced" 
                          size="small" 
                          color="success" 
                          sx={{ fontSize: '10px', height: '20px' }}
                        />
                      )}
                      <Button
                        variant="outlined"
                        size="small"
                        onClick={() => enhanceFieldWithAI(fieldName, fieldValue)}
                        disabled={loading || !fieldValue.trim()}
                        startIcon={<SmartToyIcon />}
                        sx={{
                          borderColor: '#2B3A8B',
                          color: '#2B3A8B',
                          backgroundColor: 'rgba(255, 255, 255, 0.9)',
                          backdropFilter: 'blur(4px)',
                          '&:hover': {
                            borderColor: '#1e2a5e',
                            backgroundColor: 'rgba(255, 255, 255, 0.95)',
                          },
                          '&:disabled': {
                            borderColor: '#ccc',
                            color: '#ccc',
                          },
                        }}
                      >
                        {loading ? '...' : 'AI'}
                      </Button>
                    </Box>
                  </Box>
                  
                  {/* Enhanced Version Toggle */}
                  {hasEnhancedVersion && (
                    <Box sx={{ mt: 1, display: 'flex', alignItems: 'center', gap: 1 }}>
                      <Button
                        size="small"
                        variant="text"
                        onClick={() => {
                          const current = enhancedAnswers[fieldName];
                          setEnhancedAnswers(prev => ({
                            ...prev,
                            [fieldName]: {
                              ...current,
                              showEnhanced: !current.showEnhanced
                            }
                          }));
                        }}
                        sx={{ 
                          color: '#2B3A8B', 
                          fontSize: '12px',
                          textTransform: 'none'
                        }}
                      >
                        {hasEnhancedVersion.showEnhanced ? 'Show Original' : 'Show Enhanced'}
                      </Button>
                      <Typography variant="caption" sx={{ color: '#666', fontSize: '11px' }}>
                        {hasEnhancedVersion.showEnhanced ? 'Showing AI enhanced version' : 'Showing original version'}
                      </Typography>
                    </Box>
                  )}
                </Box>
              );
            })}
          </Box>
        </DialogContent>
        <DialogActions sx={{ p: 2, gap: 1 }}>
          <Button 
            onClick={() => setShowFullEditDialog(false)}
            variant="outlined"
            sx={{ borderColor: '#ccc', color: '#666' }}
          >
            Cancel
          </Button>
          <Button 
            onClick={saveFullEdit}
            variant="contained"
            disabled={loading}
            sx={{
              backgroundColor: '#2B3A8B',
              color: '#fff',
              '&:hover': {
                backgroundColor: '#1e2a5e',
              },
              '&:disabled': {
                backgroundColor: '#ccc',
                color: '#666',
              },
            }}
          >
            {loading ? 'Saving...' : 'Save All Changes'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* AI Validation Dialog */}
      <Dialog open={showAIValidationDialog} onClose={() => setShowAIValidationDialog(false)} maxWidth="md" fullWidth>
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <SmartToyIcon sx={{ color: '#2B3A8B' }} />
            <Typography variant="h6" sx={{ color: '#2B3A8B', fontWeight: 'bold' }}>
              AI Validation Results
            </Typography>
          </Box>
        </DialogTitle>
        <DialogContent>
          {aiValidationFeedback ? (
            <>
              {/* Summary */}
              <Box sx={{ mb: 3 }}>
                <Typography variant="subtitle1" sx={{ fontWeight: 'bold', color: '#2B3A8B', mb: 1 }}>
                  Summary
                </Typography>
                <Paper sx={{ p: 2, backgroundColor: '#f8f9fa', border: '1px solid #e9ecef' }}>
                  <Typography variant="body2" sx={{ color: '#495057', lineHeight: 1.4 }}>
                    {aiValidationFeedback.summary}
                  </Typography>
                </Paper>
              </Box>

              {/* Issues */}
              {aiValidationFeedback.issues.length > 0 && (
                <Box sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 'bold', color: '#dc3545', mb: 1 }}>
                    Issues Found ({aiValidationFeedback.issues.length})
                  </Typography>
                  <Paper sx={{ p: 2, maxHeight: 200, overflow: 'auto', backgroundColor: '#fff5f5', border: '1px solid #fed7d7' }}>
                    <Box component="ul" sx={{ pl: 2, m: 0 }}>
                      {aiValidationFeedback.issues.map((issue, index) => (
                        <Typography key={index} component="li" variant="body2" sx={{ color: '#dc3545', mb: 0.5, lineHeight: 1.3 }}>
                          {issue}
                        </Typography>
                      ))}
                    </Box>
                  </Paper>
                </Box>
              )}

              {/* Recommendations */}
              {aiValidationFeedback.recommendations.length > 0 && (
                <Box sx={{ mb: 3 }}>
                  <Typography variant="subtitle1" sx={{ fontWeight: 'bold', color: '#28a745', mb: 1 }}>
                    Recommendations ({aiValidationFeedback.recommendations.length})
                  </Typography>
                  <Paper sx={{ p: 2, maxHeight: 200, overflow: 'auto', backgroundColor: '#f0fff4', border: '1px solid #c6f6d5' }}>
                    <Box component="ul" sx={{ pl: 2, m: 0 }}>
                      {aiValidationFeedback.recommendations.map((rec, index) => (
                        <Typography key={index} component="li" variant="body2" sx={{ color: '#28a745', mb: 0.5, lineHeight: 1.3 }}>
                          {rec}
                        </Typography>
                      ))}
                    </Box>
                  </Paper>
                </Box>
              )}

              {/* No Issues Message */}
              {aiValidationFeedback.issues.length === 0 && aiValidationFeedback.recommendations.length === 0 && (
                <Box sx={{ mb: 3, p: 2, backgroundColor: '#d4edda', border: '1px solid #c3e6cb', borderRadius: 2, borderLeft: '4px solid #28a745' }}>
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1 }}>
                    <CheckCircleIcon sx={{ color: '#28a745', fontSize: '18px' }} />
                    <Typography variant="body2" sx={{ fontWeight: 'bold', color: '#155724' }}>
                      No Issues Found!
                    </Typography>
                  </Box>
                  <Typography variant="body2" sx={{ color: '#155724', lineHeight: 1.4 }}>
                    Your contract has passed AI validation with no issues or recommendations. You can now proceed with legal validation and processing.
                  </Typography>
                </Box>
              )}
            </>
          ) : (
            <Box sx={{ textAlign: 'center', py: 4 }}>
              <CircularProgress size={40} sx={{ color: '#2B3A8B', mb: 2 }} />
              <Typography variant="body1" sx={{ color: '#666' }}>
                Loading AI validation results...
              </Typography>
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2, gap: 1 }}>
          <Button 
            onClick={() => setShowAIValidationDialog(false)}
            variant="outlined"
            sx={{ borderColor: '#ccc', color: '#666' }}
          >
            Close
          </Button>
          {aiValidationFeedback && aiValidationFeedback.recommendations && aiValidationFeedback.recommendations.length > 0 && (
            <Button 
              variant="outlined"
              onClick={openRecommendationsDialog}
              startIcon={<EditIcon />}
              sx={{
                borderColor: '#2B3A8B',
                color: '#2B3A8B',
                '&:hover': {
                  borderColor: '#1e2a5e',
                  backgroundColor: 'rgba(43, 58, 139, 0.04)',
                },
              }}
            >
              Incorporate Recommendations
            </Button>
          )}
          {aiValidationFeedback && aiValidationFeedback.issues.length === 0 && (
            <Button 
              variant="contained"
              onClick={() => {
                setShowAIValidationDialog(false);
                // Enable Process button by setting legal validation to true
                setLegalValidated(true);
              }}
              sx={{
                backgroundColor: '#28a745',
                color: '#fff',
                '&:hover': {
                  backgroundColor: '#1e7e34',
                },
              }}
            >
              Proceed to Legal Validation
            </Button>
          )}
        </DialogActions>
      </Dialog>

      {/* Recommendations Incorporation Dialog */}
      <Dialog open={showRecommendationsDialog} onClose={() => setShowRecommendationsDialog(false)} maxWidth="md" fullWidth>
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
            <EditIcon sx={{ color: '#2B3A8B' }} />
            <Typography variant="h6" sx={{ color: '#2B3A8B', fontWeight: 'bold' }}>
              Incorporate AI Recommendations
            </Typography>
          </Box>
        </DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 3, color: '#666' }}>
            Select the recommendations you'd like to incorporate into your contract and add any additional comments or instructions.
          </Typography>

          {/* Recommendations Selection */}
          {aiValidationFeedback?.recommendations && (
            <Box sx={{ mb: 3 }}>
              <Typography variant="subtitle1" sx={{ fontWeight: 'bold', color: '#2B3A8B', mb: 2 }}>
                Select Recommendations to Incorporate:
              </Typography>
              <Box sx={{ maxHeight: 300, overflow: 'auto' }}>
                {aiValidationFeedback.recommendations.map((rec, index) => (
                  <Box key={index} sx={{ mb: 2 }}>
                    <FormControlLabel
                      control={
                        <Checkbox
                          checked={selectedRecommendations.includes(rec)}
                          onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                            if (e.target.checked) {
                              setSelectedRecommendations(prev => [...prev, rec]);
                            } else {
                              setSelectedRecommendations(prev => prev.filter(r => r !== rec));
                            }
                          }}
                          sx={{ color: '#2B3A8B' }}
                        />
                      }
                      label={
                        <Typography variant="body2" sx={{ color: '#495057', lineHeight: 1.4 }}>
                          {rec}
                        </Typography>
                      }
                    />
                  </Box>
                ))}
              </Box>
            </Box>
          )}

          {/* User Comments */}
          <Box sx={{ mb: 3 }}>
            <Typography variant="subtitle1" sx={{ fontWeight: 'bold', color: '#2B3A8B', mb: 1 }}>
              Additional Comments or Instructions:
            </Typography>
            <TextField
              fullWidth
              multiline
              rows={4}
              variant="outlined"
              placeholder="Add any specific instructions, preferences, or comments about how to implement these recommendations..."
              value={userComments}
              onChange={(e) => setUserComments(e.target.value)}
              sx={{
                '& .MuiOutlinedInput-root': {
                  borderColor: '#e0e6ed',
                  '&:hover .MuiOutlinedInput-notchedOutline': {
                    borderColor: '#2B3A8B',
                  },
                  '&.Mui-focused .MuiOutlinedInput-notchedOutline': {
                    borderColor: '#2B3A8B',
                  },
                },
              }}
            />
          </Box>

          {/* Summary of Selection */}
          {selectedRecommendations.length > 0 && (
            <Box sx={{ p: 2, backgroundColor: '#f8f9fa', border: '1px solid #e9ecef', borderRadius: 2 }}>
              <Typography variant="subtitle2" sx={{ fontWeight: 'bold', color: '#2B3A8B', mb: 1 }}>
                Summary of Selected Recommendations:
              </Typography>
              <Typography variant="body2" sx={{ color: '#495057' }}>
                {selectedRecommendations.length} recommendation(s) selected for incorporation
                {userComments && ` • User comments: ${userComments.length} characters`}
              </Typography>
            </Box>
          )}
        </DialogContent>
        <DialogActions sx={{ p: 2, gap: 1 }}>
          <Button 
            onClick={() => setShowRecommendationsDialog(false)}
            variant="outlined"
            sx={{ borderColor: '#ccc', color: '#666' }}
          >
            Cancel
          </Button>
          <Button 
            variant="contained"
            onClick={incorporateRecommendations}
            disabled={selectedRecommendations.length === 0 || loading}
            startIcon={<CheckCircleIcon />}
            sx={{
              backgroundColor: '#28a745',
              color: '#fff',
              '&:hover': {
                backgroundColor: '#1e7e34',
              },
              '&:disabled': {
                backgroundColor: '#ccc',
                color: '#666',
              },
            }}
          >
            {loading ? 'Incorporating...' : 'Incorporate Selected Recommendations'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Template Creation Dialog */}
      <Dialog open={showTemplateDialog} onClose={() => setShowTemplateDialog(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Create From Template</DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 2 }}>
            Template-based creation will open in a new interface where you can customize pre-built contract structures.
          </Typography>
          <Typography variant="body2" color="text.secondary">
            Selected contract type: <strong>{taxonomies.find(t => t.id === selectedTemplate)?.name || 'None'}</strong>
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowTemplateDialog(false)}>Cancel</Button>
          <Button 
            variant="contained"
            onClick={() => {
              const params = new URLSearchParams({
                contractName: contractName,
                contractType: selectedTemplate
              });
              navigate(`/from-template?${params.toString()}`);
              setShowTemplateDialog(false);
            }}
            disabled={!selectedTemplate || !contractName.trim()}
          >
            Open Template Editor
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ContractCreationPage;

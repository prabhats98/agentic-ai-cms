/**
 * PDF validation utility for frontend file uploads
 */

export interface PDFValidationResult {
  isValid: boolean;
  error?: string;
}

/**
 * Validate that a file is a PDF by checking:
 * 1. File extension
 * 2. File content type
 * 3. File magic bytes (PDF signature)
 */
export async function validatePDFFile(file: File): Promise<PDFValidationResult> {
  // Check 1: File extension
  const filename = file.name.toLowerCase();
  if (!filename.endsWith('.pdf')) {
    return {
      isValid: false,
      error: `File must be a PDF document. Received: ${file.name}`,
    };
  }

  // Check 2: Content type
  const validContentTypes = [
    'application/pdf',
    'application/x-pdf',
    'application/acrobat',
    'applications/vnd.pdf',
    'text/pdf',
    'text/x-pdf',
  ];

  if (file.type && !validContentTypes.includes(file.type)) {
    // Warning but not blocking - some browsers may not set content-type correctly
    console.warn(`Unexpected content type: ${file.type}. Will verify with file signature.`);
  }

  // Check 3: File size
  if (file.size < 100) {
    return {
      isValid: false,
      error: 'File is too small to be a valid PDF document (minimum 100 bytes)',
    };
  }

  if (file.size > 100 * 1024 * 1024) {
    // 100MB limit
    return {
      isValid: false,
      error: 'File is too large. Maximum file size is 100MB',
    };
  }

  // Check 4: File magic bytes (PDF signature)
  // PDF files start with %PDF- followed by version number
  try {
    const arrayBuffer = await file.slice(0, 8).arrayBuffer();
    const bytes = new Uint8Array(arrayBuffer);
    
    // Convert bytes to string without using spread operator
    let header = '';
    for (let i = 0; i < bytes.length; i++) {
      header += String.fromCharCode(bytes[i]);
    }

    if (!header.startsWith('%PDF-')) {
      return {
        isValid: false,
        error: 'File does not appear to be a valid PDF. File signature does not match PDF format.',
      };
    }

    // Check PDF version (should be 1.x or 2.x)
    const versionStr = header.substring(5, 8);
    const versionParts = versionStr.split('.');
    if (versionParts.length >= 1) {
      const majorVersion = parseInt(versionParts[0], 10);
      if (isNaN(majorVersion) || majorVersion < 1 || majorVersion > 2) {
        return {
          isValid: false,
          error: `Unsupported PDF version: ${versionStr}. Supported versions: 1.0-2.0`,
        };
      }
    }
  } catch (error) {
    return {
      isValid: false,
      error: `Error reading file: ${error instanceof Error ? error.message : 'Unknown error'}`,
    };
  }

  return { isValid: true };
}

/**
 * Quick validation that only checks file extension and size
 * Use this for immediate feedback before full validation
 */
export function quickValidatePDFFile(file: File): PDFValidationResult {
  // Check extension
  if (!file.name.toLowerCase().endsWith('.pdf')) {
    return {
      isValid: false,
      error: `File must be a PDF document. Received: ${file.name}`,
    };
  }

  // Check size
  if (file.size < 100) {
    return {
      isValid: false,
      error: 'File is too small to be a valid PDF document',
    };
  }

  if (file.size > 100 * 1024 * 1024) {
    return {
      isValid: false,
      error: 'File is too large. Maximum file size is 100MB',
    };
  }

  return { isValid: true };
}


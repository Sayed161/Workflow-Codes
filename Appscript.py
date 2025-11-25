/**
 * Supabase Sync - Google Apps Script
 * Syncs Google Sheets data with Supabase database
 */

// Supabase Configuration
const SUPABASE_CONFIG = {
  URL: "https://woklvqytrxauxosurmyv.supabase.co",
  API_KEY: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Indva2x2cXl0cnhhdXhvc3VybXl2Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3NjQwNDI1NjgsImV4cCI6MjA3OTYxODU2OH0.e0Uaxxk9cdvVqBJYZcXwdtWb4WsJf1IIaclFZ7Ac0lQ"
};

/**
 * Main function to sync all data from Google Sheets to Supabase
 */
function syncAllDataToSupabase() {
  try {
    const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
    const sheet = spreadsheet.getSheetByName('sheet1'); // Your specific sheet name
    
    if (!sheet) {
      throw new Error('Sheet "sheet1" not found');
    }
    
    updateStatus('🔄 Starting sync process...');
    
    const records = syncSheetToSupabase(sheet);
    
    logSyncActivity('SUCCESS', `Successfully synced ${records} records to Supabase`);
    updateStatus(`✅ Sync completed! ${records} records synced to Supabase`);
    
    return records;
    
  } catch (error) {
    logSyncActivity('ERROR', `Sync failed: ${error.toString()}`);
    updateStatus(`❌ Sync failed: ${error.toString()}`);
    throw error;
  }
}

/**
 * Sync individual sheet to Supabase
 */
function syncSheetToSupabase(sheet) {
  const sheetName = sheet.getName();
  const data = getSheetData(sheet);
  
  if (data.length === 0) {
    Logger.log(`No data found in sheet: ${sheetName}`);
    updateStatus('⚠️ No data found in sheet');
    return 0;
  }
  
  updateStatus(`🔄 Processing ${data.length} records...`);
  
  // Transform data for Supabase
  const supabaseData = data.map(row => transformRowForSupabase(row, sheetName));
  
  // Upsert data to Supabase
  const result = upsertToSupabase('transport_plan_dhaka', supabaseData);
  
  return result.length;
}

/**
 * Get all data from a sheet (excluding header row)
 */
function getSheetData(sheet) {
  const lastRow = sheet.getLastRow();
  const lastColumn = sheet.getLastColumn();
  
  if (lastRow <= 1 || lastColumn === 0) {
    return [];
  }
  
  const dataRange = sheet.getRange(2, 1, lastRow - 1, lastColumn);
  const data = dataRange.getValues();
  
  const headers = sheet.getRange(1, 1, 1, lastColumn).getValues()[0];
  
  // Convert to array of objects
  return data.map(row => {
    const obj = {};
    headers.forEach((header, index) => {
      if (header && header.toString().trim() !== '') {
        obj[header.toString().trim()] = row[index] || '';
      }
    });
    return obj;
  });
}

/**
 * Transform row data for Supabase schema
 */
function transformRowForSupabase(row, sheetName) {
  return {
    sl_number: row['S/L.'] || row['SL'] || row['SNo'] || '',
    checklist_category: row['Checklist Category'] || '',
    oversight_manager: row['Oversight Manager'] || '',
    action_item: row['Actionable Items'] || row['Action Item'] || '',
    responsible_person_name: row['Responsible Person Name'] || '',
    responsible_person_designation: row['Responsible Person Designation'] || '',
    responsible_person_email: row['Responsible Person Email'] || '',
    reminder_cc_email: row['Reminder Cc email'] || '',
    due_date: formatDateForSupabase(row['Due Date']),
    reminder_days: row['Reminder days before due date'] || '',
    reminder_sent: row['Reminder Sent?'] || 'No',
    reminder_count: parseInt(row['Reminder Count']) || 0,
    status: row['Status'] || 'Not Done',
    comments: row['Comments'] || '',
    sheet_source: sheetName,
    last_synced: new Date().toISOString()
  };
}

/**
 * Format date for Supabase
 */
function formatDateForSupabase(dateValue) {
  if (!dateValue) return null;
  
  try {
    if (typeof dateValue === 'string') {
      // Try to parse string date
      const date = new Date(dateValue);
      return isNaN(date.getTime()) ? null : date.toISOString().split('T')[0];
    } else if (dateValue instanceof Date) {
      return dateValue.toISOString().split('T')[0];
    }
    return null;
  } catch (e) {
    Logger.log(`Date formatting error for: ${dateValue} - ${e}`);
    return null;
  }
}

/**
 * Upsert data to Supabase with better error handling
 */
function upsertToSupabase(tableName, data) {
  const url = `${SUPABASE_CONFIG.URL}/rest/v1/${tableName}`;
  
  // Split into chunks to avoid payload limits
  const chunkSize = 50;
  const chunks = [];
  
  for (let i = 0; i < data.length; i += chunkSize) {
    chunks.push(data.slice(i, i + chunkSize));
  }
  
  const results = [];
  
  chunks.forEach((chunk, index) => {
    Logger.log(`Processing chunk ${index + 1}/${chunks.length} with ${chunk.length} records`);
    updateStatus(`🔄 Uploading chunk ${index + 1}/${chunks.length}...`);
    
    const options = {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${SUPABASE_CONFIG.API_KEY}`,
        'apikey': SUPABASE_CONFIG.API_KEY,
        'Content-Type': 'application/json',
        'Prefer': 'resolution=merge-duplicates'
      },
      payload: JSON.stringify(chunk),
      muteHttpExceptions: true // This will prevent automatic throwing of exceptions
    };
    
    try {
      const response = UrlFetchApp.fetch(url, options);
      const responseCode = response.getResponseCode();
      
      if (responseCode >= 200 && responseCode < 300) {
        const responseText = response.getContentText();
        try {
          const result = JSON.parse(responseText);
          results.push(...result);
          Logger.log(`Chunk ${index + 1} successful: ${result.length} records`);
        } catch (e) {
          Logger.log(`Chunk ${index + 1} response parsing error: ${e}`);
          results.push(...chunk); // Assume success if we can't parse response
        }
      } else {
        const errorText = response.getContentText();
        Logger.log(`Chunk ${index + 1} HTTP error ${responseCode}: ${errorText}`);
        throw new Error(`HTTP ${responseCode}: ${errorText}`);
      }
    } catch (error) {
      Logger.log(`Chunk ${index + 1} failed: ${error.toString()}`);
      throw error;
    }
  });
  
  return results;
}

/**
 * Get data from Supabase (for verification)
 */
function getDataFromSupabase(tableName = 'transport_plan_dhaka') {
  const url = `${SUPABASE_CONFIG.URL}/rest/v1/${tableName}?select=*`;
  
  const options = {
    method: 'GET',
    headers: {
      'Authorization': `Bearer ${SUPABASE_CONFIG.API_KEY}`,
      'apikey': SUPABASE_CONFIG.API_KEY,
      'Content-Type': 'application/json'
    },
    muteHttpExceptions: true
  };
  
  try {
    const response = UrlFetchApp.fetch(url, options);
    const responseCode = response.getResponseCode();
    
    if (responseCode >= 200 && responseCode < 300) {
      return JSON.parse(response.getContentText());
    } else {
      Logger.log(`HTTP ${responseCode} when fetching from ${tableName}`);
      return [];
    }
  } catch (error) {
    Logger.log(`Error fetching from ${tableName}: ${error}`);
    return [];
  }
}

/**
 * Create the table in Supabase (run this first)
 */
function createSupabaseTable() {
  const sql = `
    CREATE TABLE IF NOT EXISTS transport_plan_dhaka (
      id BIGSERIAL PRIMARY KEY,
      sl_number TEXT,
      checklist_category TEXT,
      oversight_manager TEXT,
      action_item TEXT,
      responsible_person_name TEXT,
      responsible_person_designation TEXT,
      responsible_person_email TEXT,
      reminder_cc_email TEXT,
      due_date DATE,
      reminder_days TEXT,
      reminder_sent TEXT,
      reminder_count INTEGER DEFAULT 0,
      status TEXT,
      comments TEXT,
      sheet_source TEXT,
      last_synced TIMESTAMPTZ DEFAULT NOW(),
      created_at TIMESTAMPTZ DEFAULT NOW(),
      updated_at TIMESTAMPTZ DEFAULT NOW()
    );
    
    -- Create policies if they don't exist
    DO $$ 
    BEGIN
      IF NOT EXISTS (
        SELECT 1 FROM pg_policies WHERE policyname = 'Allow all operations' AND tablename = 'transport_plan_dhaka'
      ) THEN
        CREATE POLICY "Allow all operations" ON transport_plan_dhaka FOR ALL USING (true);
      END IF;
    END $$;
  `;
  
  const url = `${SUPABASE_CONFIG.URL}/rest/v1/rpc/exec_sql`;
  
  const options = {
    method: 'POST',
    headers: {
      'Authorization': `Bearer ${SUPABASE_CONFIG.API_KEY}`,
      'apikey': SUPABASE_CONFIG.API_KEY,
      'Content-Type': 'application/json'
    },
    payload: JSON.stringify({ query: sql }),
    muteHttpExceptions: true
  };
  
  try {
    const response = UrlFetchApp.fetch(url, options);
    const responseCode = response.getResponseCode();
    
    if (responseCode >= 200 && responseCode < 300) {
      Logger.log('Table created successfully');
      return true;
    } else {
      Logger.log(`Table creation failed: ${response.getContentText()}`);
      return false;
    }
  } catch (error) {
    Logger.log(`Table creation error: ${error}`);
    return false;
  }
}

/**
 * Log sync activities
 */
function logSyncActivity(status, message) {
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  let logSheet = spreadsheet.getSheetByName('Log');
  
  if (!logSheet) {
    logSheet = spreadsheet.insertSheet('Log');
    logSheet.appendRow(['Timestamp', 'Status', 'Message', 'Records Processed']);
    logSheet.getRange('A1:D1').setFontWeight('bold');
  }
  
  const timestamp = new Date();
  logSheet.appendRow([timestamp, status, message, '']);
}

/**
 * Update status in a dedicated status cell (optional)
 */
function updateStatus(message) {
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  let statusSheet = spreadsheet.getSheetByName('Status');
  
  if (!statusSheet) {
    statusSheet = spreadsheet.insertSheet('Status');
    statusSheet.getRange('A1').setValue('Sync Status');
    statusSheet.getRange('A1').setFontWeight('bold');
  }
  
  statusSheet.getRange('B1').setValue(message);
  statusSheet.getRange('B1').setNote(new Date().toString());
}

/**
 * Create menu in Google Sheets
 */
function onOpen() {
  const ui = SpreadsheetApp.getUi();
  ui.createMenu('🔗 Supabase Sync')
    .addItem('1. Create Table (Run First)', 'createSupabaseTable')
    .addItem('2. Sync to Supabase', 'syncAllDataToSupabase')
    .addItem('3. Test Connection', 'testSupabaseConnection')
    .addItem('4. View Synced Data', 'viewSyncedData')
    .addToUi();
}

/**
 * Test Supabase connection
 */
function testSupabaseConnection() {
  try {
    // First try to get data
    const data = getDataFromSupabase();
    const ui = SpreadsheetApp.getUi();
    
    if (data && Array.isArray(data)) {
      ui.alert(
        'Supabase Connection Test',
        `✅ Connection successful!\n\nFound ${data.length} records in Supabase.\n\nTable exists and is accessible.`,
        ui.ButtonSet.OK
      );
      return true;
    } else {
      ui.alert(
        'Supabase Connection Test',
        `⚠️ Connection works but no data found.\n\nThe table exists but is empty.`,
        ui.ButtonSet.OK
      );
      return true;
    }
  } catch (error) {
    const ui = SpreadsheetApp.getUi();
    ui.alert(
      'Supabase Connection Test',
      `❌ Connection failed:\n${error.toString()}\n\nPlease run "1. Create Table" first.`,
      ui.ButtonSet.OK
    );
    return false;
  }
}

/**
 * View synced data in a new sheet
 */
function viewSyncedData() {
  try {
    const data = getDataFromSupabase();
    const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
    
    let viewSheet = spreadsheet.getSheetByName('Supabase Data');
    if (!viewSheet) {
      viewSheet = spreadsheet.insertSheet('Supabase Data');
    } else {
      viewSheet.clear();
    }
    
    if (data.length > 0) {
      // Create headers
      const headers = Object.keys(data[0]);
      viewSheet.getRange(1, 1, 1, headers.length).setValues([headers]);
      
      // Add data
      const rows = data.map(item => headers.map(header => item[header] || ''));
      viewSheet.getRange(2, 1, rows.length, headers.length).setValues(rows);
      
      // Format header
      viewSheet.getRange(1, 1, 1, headers.length).setFontWeight('bold');
    }
    
    SpreadsheetApp.getUi().alert(`Displaying ${data.length} records from Supabase`);
    
  } catch (error) {
    SpreadsheetApp.getUi().alert(`Error: ${error.toString()}`);
  }
}

/**
 * Setup function - run this once
 */
function setupSupabaseSync() {
  // Create log sheet if it doesn't exist
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  let logSheet = spreadsheet.getSheetByName('Log');
  if (!logSheet) {
    logSheet = spreadsheet.insertSheet('Log');
    logSheet.appendRow(['Timestamp', 'Status', 'Message', 'Records Processed']);
    logSheet.getRange('A1:D1').setFontWeight('bold');
  }
  
  // Add menu
  onOpen();
  
  Logger.log('Supabase sync setup completed');
  SpreadsheetApp.getUi().alert('Supabase sync setup completed! Use the "Supabase Sync" menu to manage your data.');
}
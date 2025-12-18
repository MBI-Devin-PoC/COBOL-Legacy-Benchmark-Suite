# PINQ Simulator Traceability Matrix

This document maps the Python simulator implementation to the original COBOL source code, providing traceability for verification and maintenance purposes.

## Overview

The PINQ Simulator (`pinq_simulator.py`) is a Python reimplementation of the mainframe Portfolio Inquiry transaction system. It replicates the behavior defined in the COBOL source code without requiring IBM z/OS, CICS, DB2, or VSAM infrastructure.

**Important Note:** The original COBOL codebase contains internal inconsistencies (map name mismatches, undefined variables, missing copybooks). This simulator represents a "best interpretation" of the intended behavior based on the available source code.

## Component Mapping

### Main Transaction Handler

| Python Class | COBOL Program | Source File | Description |
|-------------|---------------|-------------|-------------|
| `PINQSimulator` | INQONLN | `src/programs/online/INQONLN.cbl` | Main inquiry orchestrator |
| `PINQSimulator.run()` | P100-PROCESS-REQUEST | Lines 53-90 | Main transaction loop |
| `PINQSimulator._security_check()` | P050-SECURITY-CHECK | Lines 139-170 | Security validation flow |
| `PINQSimulator.display_menu()` | P200-DISPLAY-MENU | Lines 92-98 | Menu display |
| `PINQSimulator.handle_portfolio_inquiry()` | P300-PORTFOLIO-INQUIRY | Lines 101-108 | Portfolio inquiry dispatch |
| `PINQSimulator.handle_history_inquiry()` | P400-HISTORY-INQUIRY | Lines 110-117 | History inquiry dispatch |

### Portfolio Inquiry Handler

| Python Class | COBOL Program | Source File | Description |
|-------------|---------------|-------------|-------------|
| `PortfolioInquiryHandler` | INQPORT | `src/programs/online/INQPORT.cbl` | Position inquiry handler |
| `PortfolioInquiryHandler.get_position()` | P200-GET-POSITION | Lines 68-83 | VSAM file read |
| Error handling | P900-NOT-FOUND | Lines 96-100 | Not found response |

### History Inquiry Handler

| Python Class | COBOL Program | Source File | Description |
|-------------|---------------|-------------|-------------|
| `HistoryInquiryHandler` | INQHIST | `src/programs/online/INQHIST.cbl` | History inquiry handler |
| `HistoryInquiryHandler.get_history()` | P200-GET-HISTORY | Lines 129-161 | DB2 cursor query |
| `ROWS_PER_PAGE = 10` | WS-HISTORY-ENTRY OCCURS 10 | Line 21 | Pagination size |

### Security Manager

| Python Class | COBOL Program | Source File | Description |
|-------------|---------------|-------------|-------------|
| `SecurityManager` | SECMGR | `src/programs/online/SECMGR.cbl` | Security manager |
| `SecurityManager.validate_user()` | P100-VALIDATE-USER | Lines 56-76 | User validation |
| `SecurityManager.authorize()` | P200-CHECK-AUTH | Lines 78-102 | Authorization check |
| `SecurityManager.log_access()` | P300-LOG-ACCESS | Lines 105-134 | Audit logging |

### Database Layer

| Python Class | COBOL/DB2 Component | Source File | Description |
|-------------|---------------------|-------------|-------------|
| `DatabaseManager` | DB2ONLN + VSAM | Multiple | Data access layer |
| `positions` table | POSFILE (VSAM) | `src/cics/PORTDFN.csd:69-79` | Portfolio positions |
| `history` table | POSHIST (DB2) | `src/programs/online/INQHIST.cbl:130-134` | Transaction history |
| `auth` table | AUTHFILE (DB2) | `src/programs/online/SECMGR.cbl:79-86` | Authorization rules |
| `audit` table | AUDITLOG (DB2) | `src/programs/online/SECMGR.cbl:117-125` | Audit trail |

## Data Structure Mapping

### Communication Area (INQCOM)

| Python Field | COBOL Field | Source | PIC Clause |
|-------------|-------------|--------|------------|
| `InquiryCommArea.function` | INQCOM-FUNCTION | `src/copybook/online/INQCOM.cpy:5` | PIC X(4) |
| `InquiryCommArea.account_no` | INQCOM-ACCOUNT-NO | `src/copybook/online/INQCOM.cpy:10` | PIC X(10) |
| `InquiryCommArea.response_code` | INQCOM-RESPONSE-CODE | `src/copybook/online/INQCOM.cpy:11` | PIC S9(8) COMP |
| `InquiryCommArea.error_msg` | INQCOM-ERROR-MSG | `src/copybook/online/INQCOM.cpy:12` | PIC X(80) |

### Function Codes

| Python Value | COBOL 88-Level | Meaning |
|-------------|----------------|---------|
| `"MENU"` | INQCOM-MENU | Display main menu |
| `"INQP"` | INQCOM-PORTFOLIO | Portfolio position inquiry |
| `"INQH"` | INQCOM-HISTORY | Transaction history inquiry |
| `"EXIT"` | INQCOM-EXIT | Terminate session |

### Response Codes

| Python Constant | Value | COBOL Equivalent | Meaning |
|----------------|-------|------------------|---------|
| `RC_SUCCESS` | 0 | DFHRESP(NORMAL) | Success |
| `RC_NOT_FOUND` | 8 | Custom | Not found / Access denied |
| `RC_ERROR` | 12 | Custom | System error |

## Screen Mapping (BMS)

### Main Menu (MENMAP)

| Screen Element | BMS Field | Source Line | Python Method |
|---------------|-----------|-------------|---------------|
| Title | INITIAL='Portfolio Management System' | `INQSET.bms:9` | `display_menu()` |
| Option 1 | INITIAL='1. Portfolio Position Inquiry' | `INQSET.bms:13` | `display_menu()` |
| Option 2 | INITIAL='2. Transaction History' | `INQSET.bms:15` | `display_menu()` |
| Option 3 | INITIAL='3. Exit' | `INQSET.bms:17` | `display_menu()` |
| Error message | ERRMSG | `INQSET.bms:19` | `display_menu()` |

### Position Display (POSMAP)

| Screen Element | BMS Field | Source Line | Python Method |
|---------------|-----------|-------------|---------------|
| Fund ID | FUNDOUT | `INQSET.bms:33` | `display_position()` |
| Fund Name | NAMEOUT | `INQSET.bms:36` | `display_position()` |
| Units | UNITOUT | `INQSET.bms:39` | `display_position()` |
| Cost Basis | COSTOUT | `INQSET.bms:42` | `display_position()` |
| Market Value | VALOUT | `INQSET.bms:45` | `display_position()` |
| Navigation | PF3=Exit PF7=Previous PF8=Next | `INQSET.bms:47-48` | `display_position()` |

### History Display (HISMAP)

| Screen Element | BMS Field | Source Line | Python Method |
|---------------|-----------|-------------|---------------|
| Date column | INITIAL='Date' | `INQSET.bms:62` | `display_history()` |
| Type column | INITIAL='Type' | `INQSET.bms:64` | `display_history()` |
| Units column | INITIAL='Units' | `INQSET.bms:66` | `display_history()` |
| Price column | INITIAL='Price' | `INQSET.bms:68` | `display_history()` |
| Amount column | INITIAL='Amount' | `INQSET.bms:70` | `display_history()` |
| Data rows | ROW1-ROW10 | `INQSET.bms:72-81` | `display_history()` |
| Navigation | PF3=Exit PF7=Previous PF8=Next | `INQSET.bms:83-84` | `display_history()` |

## Known Discrepancies in Original COBOL

The following issues were identified in the original COBOL source and resolved in the simulator:

1. **Map Name Mismatch** (`INQONLN.cbl`)
   - COBOL uses: `RECEIVE MAP('INQMAP')`, `SEND MAP('INQMNU')`
   - BMS defines: `MENMAP`, `POSMAP`, `HISMAP`, `ERRMAP`
   - Resolution: Simulator uses behavior implied by BMS definitions

2. **Field Name Mismatch** (`INQONLN.cbl`)
   - COBOL references: `WS-COMMAREA-FUNCTION`, `WS-ERROR-MESSAGE`
   - Copybook defines: `INQCOM-FUNCTION`, `INQCOM-ERROR-MSG`
   - Resolution: Simulator uses copybook field names

3. **Undefined Variable** (`INQHIST.cbl:125`)
   - COBOL references: `WS-DB2-TOKEN` (never defined)
   - Resolution: Simulator manages connection state internally

4. **Type Mismatch** (`SECMGR.cbl:81`)
   - COBOL uses SQLCA structure as COUNT(*) target
   - Resolution: Simulator uses proper integer variable

## Testing Approach

Since the original COBOL system cannot be executed, verification is based on:

1. **Spec-based testing**: Test cases derived from COBOL source code behavior
2. **Flow equivalence**: Same state machine (MENU → INQP/INQH → EXIT)
3. **Field equivalence**: Same data fields as BMS map definitions
4. **Response code equivalence**: Consistent error handling patterns

## Sample Test Cases

| Test Case | Expected Behavior | COBOL Source Reference |
|-----------|-------------------|------------------------|
| Valid account lookup | Return position data, RC=0 | `INQPORT.cbl:78-79` |
| Invalid account lookup | Return "Position not found", RC=8 | `INQPORT.cbl:96-99` |
| History pagination | 10 rows per page, ordered by date DESC | `INQHIST.cbl:21,130-134` |
| Unauthorized user | Return "Access denied", RC=8 | `SECMGR.cbl:93-95` |
| Audit logging | Log entry created on access | `SECMGR.cbl:117-125` |

## Usage

```bash
# Run with default test user
python pinq_simulator.py

# Run with specific user
python pinq_simulator.py USERNAME
```

The simulator creates a `portfolio.db` SQLite database with sample data on first run.

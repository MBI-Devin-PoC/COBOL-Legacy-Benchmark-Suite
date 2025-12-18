#!/usr/bin/env python3
"""
PINQ Simulator - Python Mock of COBOL Portfolio Inquiry System

This simulator replicates the behavior of the mainframe PINQ transaction
as defined in the COBOL-Legacy-Benchmark-Suite repository.

Traceability:
- Main handler: src/programs/online/INQONLN.cbl
- Portfolio inquiry: src/programs/online/INQPORT.cbl
- History inquiry: src/programs/online/INQHIST.cbl
- Security manager: src/programs/online/SECMGR.cbl
- Screen definitions: src/maps/INQSET.bms
- Communication area: src/copybook/online/INQCOM.cpy

Response Codes (from INQCOM.cpy):
- 0: Success
- 8: Not found / Access denied
- 12: System error
"""

import sqlite3
import os
import sys
from datetime import datetime
from typing import Optional, Tuple, List, Dict
from dataclasses import dataclass

# =============================================================================
# Data Structures (derived from src/copybook/online/INQCOM.cpy)
# =============================================================================

@dataclass
class InquiryCommArea:
    """
    Communication area for inquiry operations.
    Traceability: src/copybook/online/INQCOM.cpy lines 4-12
    
    COBOL Definition:
        01  INQCOM-AREA.
            05 INQCOM-FUNCTION         PIC X(4).
            05 INQCOM-ACCOUNT-NO       PIC X(10).
            05 INQCOM-RESPONSE-CODE    PIC S9(8) COMP.
            05 INQCOM-ERROR-MSG        PIC X(80).
    """
    function: str = "MENU"  # MENU, INQP, INQH, EXIT
    account_no: str = ""
    response_code: int = 0
    error_msg: str = ""


@dataclass
class PositionRecord:
    """
    Portfolio position record.
    Traceability: Derived from src/maps/INQSET.bms POSMAP (lines 23-49)
    and src/programs/online/INQPORT.cbl
    
    Fields shown on POSMAP:
    - Fund ID (FUNDOUT)
    - Fund Name (NAMEOUT)
    - Units (UNITOUT)
    - Cost Basis (COSTOUT)
    - Market Value (VALOUT)
    """
    account_no: str
    fund_id: str
    fund_name: str
    units: float
    cost_basis: float
    market_value: float


@dataclass
class HistoryRecord:
    """
    Transaction history record.
    Traceability: src/programs/online/INQHIST.cbl lines 21-26
    and src/maps/INQSET.bms HISMAP (lines 53-85)
    
    COBOL Definition (WS-HISTORY-ENTRY):
        10 WS-TRANS-DATE    PIC X(10).
        10 WS-TRANS-TYPE    PIC X(4).
        10 WS-TRANS-UNITS   PIC S9(9)V99 COMP-3.
        10 WS-TRANS-PRICE   PIC S9(9)V99 COMP-3.
        10 WS-TRANS-AMOUNT  PIC S9(9)V99 COMP-3.
    """
    account_no: str
    trans_date: str
    trans_type: str  # BUY, SELL, DIV, XFER
    units: float
    price: float
    amount: float


@dataclass
class AuditRecord:
    """
    Security audit log record.
    Traceability: src/programs/online/SECMGR.cbl lines 117-125
    
    COBOL INSERT statement fields:
    (TIMESTAMP, USER_ID, TERMINAL_ID, TRANS_ID, PROGRAM, ACCESS_TYPE)
    """
    timestamp: str
    user_id: str
    terminal_id: str
    trans_id: str
    program: str
    access_type: str


# =============================================================================
# Response Codes (derived from COBOL patterns)
# =============================================================================

RC_SUCCESS = 0      # Normal completion
RC_NOT_FOUND = 8    # Record not found or access denied
RC_ERROR = 12       # System error


# =============================================================================
# Database Layer
# =============================================================================

class DatabaseManager:
    """
    SQLite-based data store replacing VSAM (POSFILE) and DB2 (POSHIST, AUDITLOG).
    
    Traceability:
    - POSFILE: src/cics/PORTDFN.csd lines 69-79
    - POSHIST: src/programs/online/INQHIST.cbl lines 130-134
    - AUDITLOG: src/programs/online/SECMGR.cbl lines 117-125
    - AUTHFILE: src/programs/online/SECMGR.cbl lines 79-86
    """
    
    def __init__(self, db_path: str = "portfolio.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_data()
    
    def _init_schema(self):
        """Create database tables matching COBOL data structures."""
        cursor = self.conn.cursor()
        
        # Positions table (replaces POSFILE VSAM)
        # Traceability: src/cics/PORTDFN.csd POSFILE definition
        # Note: Composite key allows multiple fund positions per account
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS positions (
                account_no TEXT NOT NULL,
                fund_id TEXT NOT NULL,
                fund_name TEXT NOT NULL,
                units REAL NOT NULL,
                cost_basis REAL NOT NULL,
                market_value REAL NOT NULL,
                PRIMARY KEY (account_no, fund_id)
            )
        """)
        
        # History table (replaces POSHIST DB2 table)
        # Traceability: src/programs/online/INQHIST.cbl cursor query
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                account_no TEXT NOT NULL,
                trans_date TEXT NOT NULL,
                trans_type TEXT NOT NULL,
                units REAL NOT NULL,
                price REAL NOT NULL,
                amount REAL NOT NULL
            )
        """)
        
        # Authorization table (replaces AUTHFILE)
        # Traceability: src/programs/online/SECMGR.cbl lines 79-86
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS auth (
                user_id TEXT NOT NULL,
                resource TEXT NOT NULL,
                access_type TEXT NOT NULL,
                PRIMARY KEY (user_id, resource, access_type)
            )
        """)
        
        # Audit log table (replaces AUDITLOG)
        # Traceability: src/programs/online/SECMGR.cbl lines 117-125
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                user_id TEXT NOT NULL,
                terminal_id TEXT NOT NULL,
                trans_id TEXT NOT NULL,
                program TEXT NOT NULL,
                access_type TEXT NOT NULL
            )
        """)
        
        self.conn.commit()
    
    def _seed_data(self):
        """Seed sample data for testing."""
        cursor = self.conn.cursor()
        
        # Check if data already exists
        cursor.execute("SELECT COUNT(*) FROM positions")
        if cursor.fetchone()[0] > 0:
            return
        
        # Sample positions
        positions = [
            ("ACCT001234", "FND001", "Growth Fund", 150.00, 15000.00, 18750.00),
            ("ACCT001234", "FND002", "Income Fund", 200.00, 20000.00, 21000.00),
            ("ACCT005678", "FND001", "Growth Fund", 500.00, 50000.00, 62500.00),
            ("ACCT005678", "FND003", "Bond Fund", 1000.00, 100000.00, 98000.00),
            ("ACCT009999", "FND002", "Income Fund", 75.00, 7500.00, 7875.00),
        ]
        cursor.executemany(
            "INSERT INTO positions VALUES (?, ?, ?, ?, ?, ?)",
            positions
        )
        
        # Sample history (10+ records for pagination testing)
        history = [
            ("ACCT001234", "2024-12-01", "BUY", 50.00, 100.00, 5000.00),
            ("ACCT001234", "2024-11-15", "BUY", 100.00, 100.00, 10000.00),
            ("ACCT001234", "2024-10-20", "DIV", 0.00, 0.00, 150.00),
            ("ACCT001234", "2024-09-10", "SELL", -25.00, 110.00, 2750.00),
            ("ACCT001234", "2024-08-05", "BUY", 25.00, 95.00, 2375.00),
            ("ACCT001234", "2024-07-01", "DIV", 0.00, 0.00, 125.00),
            ("ACCT001234", "2024-06-15", "BUY", 50.00, 98.00, 4900.00),
            ("ACCT001234", "2024-05-20", "XFER", 100.00, 0.00, 0.00),
            ("ACCT001234", "2024-04-10", "BUY", 75.00, 92.00, 6900.00),
            ("ACCT001234", "2024-03-05", "DIV", 0.00, 0.00, 100.00),
            ("ACCT001234", "2024-02-15", "SELL", -50.00, 105.00, 5250.00),
            ("ACCT001234", "2024-01-10", "BUY", 100.00, 90.00, 9000.00),
            ("ACCT005678", "2024-12-01", "BUY", 200.00, 125.00, 25000.00),
            ("ACCT005678", "2024-11-01", "BUY", 300.00, 100.00, 30000.00),
        ]
        cursor.executemany(
            "INSERT INTO history (account_no, trans_date, trans_type, units, price, amount) VALUES (?, ?, ?, ?, ?, ?)",
            history
        )
        
        # Sample authorizations
        auth = [
            ("TESTUSER", "INQONLN", "READ"),
            ("TESTUSER", "INQPORT", "READ"),
            ("TESTUSER", "INQHIST", "READ"),
            ("ADMIN", "INQONLN", "READ"),
            ("ADMIN", "INQPORT", "READ"),
            ("ADMIN", "INQHIST", "READ"),
        ]
        cursor.executemany(
            "INSERT INTO auth VALUES (?, ?, ?)",
            auth
        )
        
        self.conn.commit()
    
    def get_position(self, account_no: str) -> Optional[PositionRecord]:
        """
        Retrieve portfolio position by account number.
        Traceability: src/programs/online/INQPORT.cbl P200-GET-POSITION (lines 68-83)
        
        COBOL equivalent:
            EXEC CICS READ FILE('POSFILE')
                      INTO(WS-POSITION-RECORD)
                      RIDFLD(POSITION-ACCOUNT OF WS-POSITION-RECORD)
                      RESP(WS-RESPONSE-CODE)
            END-EXEC.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT * FROM positions WHERE account_no = ? LIMIT 1",
            (account_no,)
        )
        row = cursor.fetchone()
        if row:
            return PositionRecord(
                account_no=row["account_no"],
                fund_id=row["fund_id"],
                fund_name=row["fund_name"],
                units=row["units"],
                cost_basis=row["cost_basis"],
                market_value=row["market_value"]
            )
        return None
    
    def get_history(self, account_no: str, limit: int = 10, offset: int = 0) -> List[HistoryRecord]:
        """
        Retrieve transaction history for account.
        Traceability: src/programs/online/INQHIST.cbl P200-GET-HISTORY (lines 129-161)
        
        COBOL cursor query:
            SELECT TRANS_DATE, TRANS_TYPE, TRANS_UNITS,
                   TRANS_PRICE, TRANS_AMOUNT
            FROM POSHIST
            WHERE ACCOUNT_NO = ?
            ORDER BY TRANS_DATE DESC
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT * FROM history 
               WHERE account_no = ? 
               ORDER BY trans_date DESC 
               LIMIT ? OFFSET ?""",
            (account_no, limit, offset)
        )
        return [
            HistoryRecord(
                account_no=row["account_no"],
                trans_date=row["trans_date"],
                trans_type=row["trans_type"],
                units=row["units"],
                price=row["price"],
                amount=row["amount"]
            )
            for row in cursor.fetchall()
        ]
    
    def get_history_count(self, account_no: str) -> int:
        """Get total history record count for pagination."""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM history WHERE account_no = ?",
            (account_no,)
        )
        return cursor.fetchone()[0]
    
    def check_authorization(self, user_id: str, resource: str, access_type: str) -> bool:
        """
        Check user authorization for resource.
        Traceability: src/programs/online/SECMGR.cbl P200-CHECK-AUTH (lines 78-102)
        
        COBOL equivalent:
            EXEC SQL
                 SELECT COUNT(*)
                 INTO :WS-DB2-AREA
                 FROM AUTHFILE
                 WHERE USER_ID = :SEC-USER-ID
                   AND RESOURCE = :SEC-RESOURCE-NAME
                   AND ACCESS_TYPE = :SEC-ACCESS-TYPE
            END-EXEC.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """SELECT COUNT(*) FROM auth 
               WHERE user_id = ? AND resource = ? AND access_type = ?""",
            (user_id, resource, access_type)
        )
        return cursor.fetchone()[0] > 0
    
    def log_audit(self, user_id: str, terminal_id: str, trans_id: str, 
                  program: str, access_type: str):
        """
        Log security audit event.
        Traceability: src/programs/online/SECMGR.cbl P300-LOG-ACCESS (lines 105-134)
        
        COBOL equivalent:
            EXEC SQL
                 INSERT INTO AUDITLOG
                 (TIMESTAMP, USER_ID, TERMINAL_ID, 
                  TRANS_ID, PROGRAM, ACCESS_TYPE)
                 VALUES
                 (:WS-TIMESTAMP, :WS-USER-ID, :WS-TERMINAL-ID,
                  :WS-TRANSACTION-ID, :WS-PROGRAM-NAME, 
                  :WS-ACCESS-TYPE)
            END-EXEC.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """INSERT INTO audit (timestamp, user_id, terminal_id, trans_id, program, access_type)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (datetime.now().isoformat(), user_id, terminal_id, trans_id, program, access_type)
        )
        self.conn.commit()
    
    def close(self):
        """Close database connection."""
        self.conn.close()


# =============================================================================
# Security Manager (SECMGR)
# Traceability: src/programs/online/SECMGR.cbl
# =============================================================================

class SecurityManager:
    """
    Security manager for user validation and authorization.
    Traceability: src/programs/online/SECMGR.cbl
    
    Operations (from SEC-REQUEST-TYPE):
    - 'V': Validate user (P100-VALIDATE-USER)
    - 'A': Authorize access (P200-CHECK-AUTH)
    - 'L': Log access (P300-LOG-ACCESS)
    """
    
    def __init__(self, db: DatabaseManager, user_id: str, terminal_id: str = "TERM"):
        self.db = db
        self.user_id = user_id
        self.terminal_id = terminal_id
    
    def validate_user(self) -> Tuple[int, str]:
        """
        Validate user credentials.
        Traceability: src/programs/online/SECMGR.cbl P100-VALIDATE-USER (lines 56-76)
        
        In the mock, we accept any non-empty user ID.
        """
        if self.user_id and len(self.user_id.strip()) > 0:
            return RC_SUCCESS, ""
        return RC_NOT_FOUND, "User validation failed"
    
    def authorize(self, resource: str, access_type: str = "READ") -> Tuple[int, str]:
        """
        Check authorization for resource access.
        Traceability: src/programs/online/SECMGR.cbl P200-CHECK-AUTH (lines 78-102)
        """
        if self.db.check_authorization(self.user_id, resource, access_type):
            return RC_SUCCESS, ""
        return RC_NOT_FOUND, "Access denied"
    
    def log_access(self, program: str, access_type: str = "READ"):
        """
        Log access to audit trail.
        Traceability: src/programs/online/SECMGR.cbl P300-LOG-ACCESS (lines 105-134)
        """
        self.db.log_audit(
            user_id=self.user_id,
            terminal_id=self.terminal_id,
            trans_id="PINQ",
            program=program,
            access_type=access_type
        )


# =============================================================================
# Portfolio Inquiry Handler (INQPORT)
# Traceability: src/programs/online/INQPORT.cbl
# =============================================================================

class PortfolioInquiryHandler:
    """
    Portfolio position inquiry handler.
    Traceability: src/programs/online/INQPORT.cbl
    """
    
    def __init__(self, db: DatabaseManager):
        self.db = db
    
    def get_position(self, comm: InquiryCommArea) -> Tuple[Optional[PositionRecord], InquiryCommArea]:
        """
        Retrieve portfolio position.
        Traceability: src/programs/online/INQPORT.cbl P200-GET-POSITION (lines 68-83)
        
        COBOL flow:
        1. Read POSFILE by account number
        2. If found, set POSITION-EXISTS flag
        3. If not found, set error message
        """
        position = self.db.get_position(comm.account_no)
        
        if position:
            # Traceability: INQPORT.cbl lines 78-79
            comm.response_code = RC_SUCCESS
            comm.error_msg = ""
        else:
            # Traceability: INQPORT.cbl P900-NOT-FOUND (lines 96-100)
            comm.response_code = RC_NOT_FOUND
            comm.error_msg = "Position not found for account"
        
        return position, comm


# =============================================================================
# History Inquiry Handler (INQHIST)
# Traceability: src/programs/online/INQHIST.cbl
# =============================================================================

class HistoryInquiryHandler:
    """
    Transaction history inquiry handler.
    Traceability: src/programs/online/INQHIST.cbl
    """
    
    ROWS_PER_PAGE = 10  # Traceability: INQHIST.cbl line 21 (OCCURS 10 TIMES)
    
    def __init__(self, db: DatabaseManager):
        self.db = db
    
    def get_history(self, comm: InquiryCommArea, page: int = 0) -> Tuple[List[HistoryRecord], int, InquiryCommArea]:
        """
        Retrieve transaction history with pagination.
        Traceability: src/programs/online/INQHIST.cbl P200-GET-HISTORY (lines 129-161)
        
        Returns: (history_records, total_count, updated_comm_area)
        """
        offset = page * self.ROWS_PER_PAGE
        history = self.db.get_history(comm.account_no, self.ROWS_PER_PAGE, offset)
        total = self.db.get_history_count(comm.account_no)
        
        if history:
            comm.response_code = RC_SUCCESS
            comm.error_msg = ""
        else:
            comm.response_code = RC_NOT_FOUND
            comm.error_msg = "No transaction history found"
        
        return history, total, comm


# =============================================================================
# Main Inquiry Handler (INQONLN)
# Traceability: src/programs/online/INQONLN.cbl
# =============================================================================

class PINQSimulator:
    """
    Main PINQ transaction simulator.
    Traceability: src/programs/online/INQONLN.cbl
    
    This class orchestrates the portfolio inquiry transaction,
    matching the flow in INQONLN.cbl P100-PROCESS-REQUEST.
    """
    
    def __init__(self, user_id: str = "TESTUSER", db_path: str = "portfolio.db"):
        self.db = DatabaseManager(db_path)
        self.security = SecurityManager(self.db, user_id)
        self.portfolio_handler = PortfolioInquiryHandler(self.db)
        self.history_handler = HistoryInquiryHandler(self.db)
        self.comm = InquiryCommArea()
        self.session_active = True
        self.current_page = 0
    
    def _clear_screen(self):
        """Clear terminal screen."""
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def _security_check(self, program: str) -> bool:
        """
        Perform security validation and authorization.
        Traceability: src/programs/online/INQONLN.cbl P050-SECURITY-CHECK (lines 139-170)
        
        COBOL flow:
        1. Validate user ('V')
        2. If valid, authorize for resource ('A')
        3. If authorized, log access ('L')
        """
        # Step 1: Validate user
        rc, msg = self.security.validate_user()
        if rc != RC_SUCCESS:
            self.comm.response_code = rc
            self.comm.error_msg = msg
            return False
        
        # Step 2: Authorize
        rc, msg = self.security.authorize(program, "READ")
        if rc != RC_SUCCESS:
            self.comm.response_code = rc
            self.comm.error_msg = msg
            return False
        
        # Step 3: Log access
        self.security.log_access(program, "READ")
        return True
    
    def display_menu(self):
        """
        Display main menu.
        Traceability: src/programs/online/INQONLN.cbl P200-DISPLAY-MENU (lines 92-98)
        and src/maps/INQSET.bms MENMAP (lines 7-19)
        
        BMS Map fields:
        - Title: 'Portfolio Management System'
        - Options: 1. Portfolio Position Inquiry
                   2. Transaction History
                   3. Exit
        """
        self._clear_screen()
        print("=" * 60)
        print("         Portfolio Management System")
        print("=" * 60)
        print(f"User: {self.security.user_id}")
        print()
        print("Select Option:")
        print()
        print("  1. Portfolio Position Inquiry")
        print("  2. Transaction History")
        print("  3. Exit")
        print()
        if self.comm.error_msg:
            print(f"\033[91mError: {self.comm.error_msg}\033[0m")
            self.comm.error_msg = ""
        print()
    
    def display_position(self, position: PositionRecord):
        """
        Display portfolio position.
        Traceability: src/maps/INQSET.bms POSMAP (lines 23-49)
        
        BMS Map fields:
        - FUNDOUT: Fund ID
        - NAMEOUT: Fund Name
        - UNITOUT: Units
        - COSTOUT: Cost Basis
        - VALOUT: Market Value
        """
        self._clear_screen()
        print("=" * 60)
        print("         Portfolio Position Inquiry")
        print("=" * 60)
        print()
        print(f"Account:      {position.account_no}")
        print()
        print(f"Fund ID:      {position.fund_id}")
        print(f"Fund Name:    {position.fund_name}")
        print()
        print(f"Units:        {position.units:,.2f}")
        print(f"Cost Basis:   ${position.cost_basis:,.2f}")
        print(f"Market Value: ${position.market_value:,.2f}")
        print()
        # Traceability: INQSET.bms line 47-48
        print("-" * 60)
        print("PF3=Menu")
        print()
    
    def display_history(self, history: List[HistoryRecord], total: int, page: int):
        """
        Display transaction history.
        Traceability: src/maps/INQSET.bms HISMAP (lines 53-85)
        
        BMS Map fields:
        - Column headers: Date, Type, Units, Price, Amount
        - 10 data rows (ROW1-ROW10)
        - Navigation: PF3=Exit, PF7=Previous, PF8=Next
        """
        self._clear_screen()
        print("=" * 60)
        print("         Transaction History Inquiry")
        print("=" * 60)
        print()
        print(f"Account: {self.comm.account_no}")
        print()
        # Column headers (Traceability: INQSET.bms lines 61-70)
        print(f"{'Date':<12} {'Type':<6} {'Units':>12} {'Price':>12} {'Amount':>14}")
        print("-" * 60)
        
        for record in history:
            print(f"{record.trans_date:<12} {record.trans_type:<6} "
                  f"{record.units:>12,.2f} ${record.price:>10,.2f} ${record.amount:>12,.2f}")
        
        print("-" * 60)
        total_pages = (total + 9) // 10
        print(f"Page {page + 1} of {total_pages} ({total} total records)")
        print()
        # Traceability: INQSET.bms lines 83-84
        print("PF3=Menu  PF7=Previous  PF8=Next")
        print()
    
    def handle_portfolio_inquiry(self):
        """
        Handle portfolio position inquiry.
        Traceability: src/programs/online/INQONLN.cbl P300-PORTFOLIO-INQUIRY (lines 101-108)
        
        COBOL equivalent:
            EXEC CICS LINK PROGRAM('INQPORT')
                      COMMAREA(WS-COMMAREA)
                      LENGTH(LENGTH OF WS-COMMAREA)
                      RESP(WS-RESPONSE-CODE)
            END-EXEC.
        """
        if not self._security_check("INQPORT"):
            return
        
        self._clear_screen()
        print("=" * 60)
        print("         Portfolio Position Inquiry")
        print("=" * 60)
        print()
        account = input("Enter Account Number: ").strip().upper()
        
        if not account:
            self.comm.error_msg = "Account number required"
            return
        
        self.comm.account_no = account
        self.comm.function = "INQP"
        
        position, self.comm = self.portfolio_handler.get_position(self.comm)
        
        if position:
            self.display_position(position)
            input("Press Enter to continue...")
        else:
            print(f"\n\033[91m{self.comm.error_msg}\033[0m")
            input("\nPress Enter to continue...")
    
    def handle_history_inquiry(self):
        """
        Handle transaction history inquiry.
        Traceability: src/programs/online/INQONLN.cbl P400-HISTORY-INQUIRY (lines 110-117)
        
        COBOL equivalent:
            EXEC CICS LINK PROGRAM('INQHIST')
                      COMMAREA(WS-COMMAREA)
                      LENGTH(LENGTH OF WS-COMMAREA)
                      RESP(WS-RESPONSE-CODE)
            END-EXEC.
        """
        if not self._security_check("INQHIST"):
            return
        
        self._clear_screen()
        print("=" * 60)
        print("         Transaction History Inquiry")
        print("=" * 60)
        print()
        account = input("Enter Account Number: ").strip().upper()
        
        if not account:
            self.comm.error_msg = "Account number required"
            return
        
        self.comm.account_no = account
        self.comm.function = "INQH"
        self.current_page = 0
        
        while True:
            history, total, self.comm = self.history_handler.get_history(
                self.comm, self.current_page
            )
            
            if not history and self.current_page == 0:
                print(f"\n\033[91m{self.comm.error_msg}\033[0m")
                input("\nPress Enter to continue...")
                return
            
            self.display_history(history, total, self.current_page)
            
            cmd = input("Command (n=next, p=prev, q=menu): ").strip().lower()
            
            if cmd == 'n' or cmd == '8':
                max_page = (total - 1) // 10
                if self.current_page < max_page:
                    self.current_page += 1
            elif cmd == 'p' or cmd == '7':
                if self.current_page > 0:
                    self.current_page -= 1
            elif cmd == 'q' or cmd == '3':
                return
    
    def run(self):
        """
        Main transaction loop.
        Traceability: src/programs/online/INQONLN.cbl P100-PROCESS-REQUEST (lines 53-90)
        
        COBOL flow:
            PERFORM P100-PROCESS-REQUEST
               THRU P100-EXIT
               UNTIL SESSION-TERMINATED.
        """
        # Initial security check
        if not self._security_check("INQONLN"):
            print(f"\033[91mSecurity Error: {self.comm.error_msg}\033[0m")
            return
        
        while self.session_active:
            self.display_menu()
            
            try:
                choice = input("Select option: ").strip()
                
                # Traceability: INQONLN.cbl lines 62-77 (EVALUATE WS-COMMAREA-FUNCTION)
                if choice == "1":
                    self.comm.function = "INQP"
                    self.handle_portfolio_inquiry()
                elif choice == "2":
                    self.comm.function = "INQH"
                    self.handle_history_inquiry()
                elif choice == "3":
                    self.comm.function = "EXIT"
                    self.session_active = False
                    print("\nSession terminated. Goodbye!")
                else:
                    self.comm.error_msg = "Invalid option selected"
                    
            except KeyboardInterrupt:
                self.session_active = False
                print("\n\nSession terminated by user.")
        
        self.db.close()


# =============================================================================
# Entry Point
# =============================================================================

def main():
    """
    Entry point for PINQ simulator.
    
    Usage:
        python pinq_simulator.py [user_id]
    
    If user_id is not provided, defaults to TESTUSER.
    """
    user_id = sys.argv[1] if len(sys.argv) > 1 else "TESTUSER"
    
    print("Initializing PINQ Simulator...")
    print(f"User: {user_id}")
    print()
    
    simulator = PINQSimulator(user_id=user_id)
    simulator.run()


if __name__ == "__main__":
    main()

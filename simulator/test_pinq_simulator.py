"""
Tests for PINQ Simulator

These tests verify that the Python simulator behaves according to the
specifications derived from the COBOL source code. Each test references
the corresponding COBOL source location in the traceability documentation.

Test Categories:
1. Database operations (position lookup, history retrieval, auth checks)
2. Security manager (validation, authorization, audit logging)
3. Inquiry handlers (portfolio, history)
4. Response codes and error handling
5. Data structure integrity
"""

import os
import pytest
import tempfile
from datetime import datetime

from pinq_simulator import (
    DatabaseManager,
    SecurityManager,
    PortfolioInquiryHandler,
    HistoryInquiryHandler,
    PINQSimulator,
    InquiryCommArea,
    PositionRecord,
    HistoryRecord,
    RC_SUCCESS,
    RC_NOT_FOUND,
    RC_ERROR,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    db = DatabaseManager(path)
    yield db
    db.close()
    os.unlink(path)


@pytest.fixture
def security_manager(temp_db):
    """Create a security manager with test user."""
    return SecurityManager(temp_db, "TESTUSER", "TERM01")


@pytest.fixture
def portfolio_handler(temp_db):
    """Create a portfolio inquiry handler."""
    return PortfolioInquiryHandler(temp_db)


@pytest.fixture
def history_handler(temp_db):
    """Create a history inquiry handler."""
    return HistoryInquiryHandler(temp_db)


# =============================================================================
# Database Tests
# Traceability: src/programs/online/INQPORT.cbl, INQHIST.cbl, SECMGR.cbl
# =============================================================================

class TestDatabaseManager:
    """Tests for DatabaseManager class."""
    
    def test_database_initialization(self, temp_db):
        """
        Test that database initializes with correct schema and sample data.
        Traceability: Database schema derived from COBOL copybooks and DB2 DDL.
        """
        # Verify positions table has data
        pos = temp_db.get_position("ACCT001234")
        assert pos is not None
        assert pos.account_no == "ACCT001234"
        
    def test_get_position_found(self, temp_db):
        """
        Test position lookup for existing account.
        Traceability: src/programs/online/INQPORT.cbl P200-GET-POSITION (lines 68-83)
        
        COBOL behavior: EXEC CICS READ FILE('POSFILE') returns record if found.
        """
        position = temp_db.get_position("ACCT001234")
        
        assert position is not None
        assert isinstance(position, PositionRecord)
        assert position.account_no == "ACCT001234"
        assert position.fund_id == "FND001"
        assert position.fund_name == "Growth Fund"
        assert position.units == 150.00
        assert position.cost_basis == 15000.00
        assert position.market_value == 18750.00
    
    def test_get_position_not_found(self, temp_db):
        """
        Test position lookup for non-existent account.
        Traceability: src/programs/online/INQPORT.cbl P900-NOT-FOUND (lines 96-100)
        
        COBOL behavior: Returns None when NOTFND condition occurs.
        """
        position = temp_db.get_position("INVALID123")
        assert position is None
    
    def test_get_history_found(self, temp_db):
        """
        Test history retrieval for account with transactions.
        Traceability: src/programs/online/INQHIST.cbl P200-GET-HISTORY (lines 129-161)
        
        COBOL behavior: SELECT from POSHIST WHERE ACCOUNT_NO = ? ORDER BY TRANS_DATE DESC
        """
        history = temp_db.get_history("ACCT001234", limit=10)
        
        assert len(history) == 10
        assert all(isinstance(h, HistoryRecord) for h in history)
        # Verify ordering (most recent first)
        assert history[0].trans_date >= history[1].trans_date
    
    def test_get_history_pagination(self, temp_db):
        """
        Test history pagination (10 rows per page).
        Traceability: src/programs/online/INQHIST.cbl line 21 (OCCURS 10 TIMES)
        
        COBOL behavior: Array fetching returns up to 10 rows at a time.
        """
        # Page 1
        page1 = temp_db.get_history("ACCT001234", limit=10, offset=0)
        # Page 2
        page2 = temp_db.get_history("ACCT001234", limit=10, offset=10)
        
        assert len(page1) == 10
        assert len(page2) == 2  # 12 total records for this account
        # Ensure no overlap
        page1_dates = {h.trans_date for h in page1}
        page2_dates = {h.trans_date for h in page2}
        assert page1_dates.isdisjoint(page2_dates)
    
    def test_get_history_not_found(self, temp_db):
        """
        Test history retrieval for account with no transactions.
        """
        history = temp_db.get_history("NONEXISTENT", limit=10)
        assert len(history) == 0
    
    def test_get_history_count(self, temp_db):
        """
        Test history count for pagination calculation.
        """
        count = temp_db.get_history_count("ACCT001234")
        assert count == 12
        
        count_empty = temp_db.get_history_count("NONEXISTENT")
        assert count_empty == 0
    
    def test_check_authorization_granted(self, temp_db):
        """
        Test authorization check for valid user/resource/access.
        Traceability: src/programs/online/SECMGR.cbl P200-CHECK-AUTH (lines 78-102)
        
        COBOL behavior: SELECT COUNT(*) FROM AUTHFILE WHERE conditions match.
        """
        assert temp_db.check_authorization("TESTUSER", "INQONLN", "READ") is True
        assert temp_db.check_authorization("TESTUSER", "INQPORT", "READ") is True
        assert temp_db.check_authorization("TESTUSER", "INQHIST", "READ") is True
    
    def test_check_authorization_denied(self, temp_db):
        """
        Test authorization check for invalid combinations.
        Traceability: src/programs/online/SECMGR.cbl lines 92-95
        
        COBOL behavior: Returns 0 count, triggers 'Access denied'.
        """
        assert temp_db.check_authorization("BADUSER", "INQONLN", "READ") is False
        assert temp_db.check_authorization("TESTUSER", "INVALID", "READ") is False
        assert temp_db.check_authorization("TESTUSER", "INQONLN", "WRITE") is False
    
    def test_log_audit(self, temp_db):
        """
        Test audit logging.
        Traceability: src/programs/online/SECMGR.cbl P300-LOG-ACCESS (lines 105-134)
        
        COBOL behavior: INSERT INTO AUDITLOG with timestamp, user, terminal, etc.
        """
        temp_db.log_audit(
            user_id="TESTUSER",
            terminal_id="TERM01",
            trans_id="PINQ",
            program="INQONLN",
            access_type="READ"
        )
        
        # Verify audit record was created
        cursor = temp_db.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM audit WHERE user_id = 'TESTUSER'")
        count = cursor.fetchone()[0]
        assert count >= 1


# =============================================================================
# Security Manager Tests
# Traceability: src/programs/online/SECMGR.cbl
# =============================================================================

class TestSecurityManager:
    """Tests for SecurityManager class."""
    
    def test_validate_user_success(self, security_manager):
        """
        Test user validation with valid user.
        Traceability: src/programs/online/SECMGR.cbl P100-VALIDATE-USER (lines 56-76)
        """
        rc, msg = security_manager.validate_user()
        assert rc == RC_SUCCESS
        assert msg == ""
    
    def test_validate_user_empty(self, temp_db):
        """
        Test user validation with empty user ID.
        Traceability: src/programs/online/SECMGR.cbl lines 66-68
        
        COBOL behavior: 'User validation failed' when user doesn't match.
        """
        sec = SecurityManager(temp_db, "", "TERM01")
        rc, msg = sec.validate_user()
        assert rc == RC_NOT_FOUND
        assert "validation failed" in msg.lower()
    
    def test_authorize_success(self, security_manager):
        """
        Test authorization for valid resource access.
        Traceability: src/programs/online/SECMGR.cbl P200-CHECK-AUTH (lines 78-102)
        """
        rc, msg = security_manager.authorize("INQONLN", "READ")
        assert rc == RC_SUCCESS
        assert msg == ""
    
    def test_authorize_denied(self, security_manager):
        """
        Test authorization denial.
        Traceability: src/programs/online/SECMGR.cbl lines 93-95
        
        COBOL behavior: 'Access denied' when no matching auth record.
        """
        rc, msg = security_manager.authorize("UNAUTHORIZED", "READ")
        assert rc == RC_NOT_FOUND
        assert "denied" in msg.lower()
    
    def test_log_access(self, security_manager):
        """
        Test that log_access creates audit record.
        Traceability: src/programs/online/SECMGR.cbl P300-LOG-ACCESS (lines 105-134)
        """
        security_manager.log_access("INQONLN", "READ")
        
        # Verify audit record exists
        cursor = security_manager.db.conn.cursor()
        cursor.execute(
            "SELECT * FROM audit WHERE user_id = ? AND program = ?",
            ("TESTUSER", "INQONLN")
        )
        row = cursor.fetchone()
        assert row is not None


# =============================================================================
# Portfolio Inquiry Handler Tests
# Traceability: src/programs/online/INQPORT.cbl
# =============================================================================

class TestPortfolioInquiryHandler:
    """Tests for PortfolioInquiryHandler class."""
    
    def test_get_position_success(self, portfolio_handler):
        """
        Test successful position retrieval.
        Traceability: src/programs/online/INQPORT.cbl P200-GET-POSITION (lines 68-83)
        """
        comm = InquiryCommArea(function="INQP", account_no="ACCT001234")
        position, updated_comm = portfolio_handler.get_position(comm)
        
        assert position is not None
        assert position.account_no == "ACCT001234"
        assert updated_comm.response_code == RC_SUCCESS
        assert updated_comm.error_msg == ""
    
    def test_get_position_not_found(self, portfolio_handler):
        """
        Test position not found error.
        Traceability: src/programs/online/INQPORT.cbl P900-NOT-FOUND (lines 96-100)
        
        COBOL behavior: Sets error message 'Position not found for account'.
        """
        comm = InquiryCommArea(function="INQP", account_no="BADACCOUNT")
        position, updated_comm = portfolio_handler.get_position(comm)
        
        assert position is None
        assert updated_comm.response_code == RC_NOT_FOUND
        assert "not found" in updated_comm.error_msg.lower()


# =============================================================================
# History Inquiry Handler Tests
# Traceability: src/programs/online/INQHIST.cbl
# =============================================================================

class TestHistoryInquiryHandler:
    """Tests for HistoryInquiryHandler class."""
    
    def test_rows_per_page_constant(self, history_handler):
        """
        Verify pagination size matches COBOL definition.
        Traceability: src/programs/online/INQHIST.cbl line 21 (OCCURS 10 TIMES)
        """
        assert history_handler.ROWS_PER_PAGE == 10
    
    def test_get_history_success(self, history_handler):
        """
        Test successful history retrieval.
        Traceability: src/programs/online/INQHIST.cbl P200-GET-HISTORY (lines 129-161)
        """
        comm = InquiryCommArea(function="INQH", account_no="ACCT001234")
        history, total, updated_comm = history_handler.get_history(comm, page=0)
        
        assert len(history) == 10
        assert total == 12
        assert updated_comm.response_code == RC_SUCCESS
    
    def test_get_history_page_2(self, history_handler):
        """
        Test second page of history.
        """
        comm = InquiryCommArea(function="INQH", account_no="ACCT001234")
        history, total, updated_comm = history_handler.get_history(comm, page=1)
        
        assert len(history) == 2  # 12 total, 10 on page 1, 2 on page 2
        assert total == 12
        assert updated_comm.response_code == RC_SUCCESS
    
    def test_get_history_not_found(self, history_handler):
        """
        Test history not found for invalid account.
        """
        comm = InquiryCommArea(function="INQH", account_no="NONEXISTENT")
        history, total, updated_comm = history_handler.get_history(comm, page=0)
        
        assert len(history) == 0
        assert total == 0
        assert updated_comm.response_code == RC_NOT_FOUND


# =============================================================================
# Communication Area Tests
# Traceability: src/copybook/online/INQCOM.cpy
# =============================================================================

class TestInquiryCommArea:
    """Tests for InquiryCommArea data structure."""
    
    def test_default_values(self):
        """
        Test default values match COBOL initialization.
        Traceability: src/copybook/online/INQCOM.cpy lines 4-12
        """
        comm = InquiryCommArea()
        assert comm.function == "MENU"
        assert comm.account_no == ""
        assert comm.response_code == 0
        assert comm.error_msg == ""
    
    def test_function_codes(self):
        """
        Test valid function codes.
        Traceability: src/copybook/online/INQCOM.cpy lines 6-9 (88-level conditions)
        
        Valid values: MENU, INQP, INQH, EXIT
        """
        valid_functions = ["MENU", "INQP", "INQH", "EXIT"]
        for func in valid_functions:
            comm = InquiryCommArea(function=func)
            assert comm.function == func


# =============================================================================
# Response Code Tests
# =============================================================================

class TestResponseCodes:
    """Tests for response code constants."""
    
    def test_response_code_values(self):
        """
        Verify response code values match COBOL conventions.
        """
        assert RC_SUCCESS == 0
        assert RC_NOT_FOUND == 8
        assert RC_ERROR == 12


# =============================================================================
# Integration Tests
# =============================================================================

class TestIntegration:
    """End-to-end integration tests."""
    
    def test_full_position_inquiry_flow(self, temp_db):
        """
        Test complete position inquiry flow.
        Traceability: src/programs/online/INQONLN.cbl P300-PORTFOLIO-INQUIRY
        """
        # Setup
        security = SecurityManager(temp_db, "TESTUSER")
        handler = PortfolioInquiryHandler(temp_db)
        
        # Security check
        rc, _ = security.validate_user()
        assert rc == RC_SUCCESS
        
        rc, _ = security.authorize("INQPORT", "READ")
        assert rc == RC_SUCCESS
        
        # Log access
        security.log_access("INQPORT", "READ")
        
        # Get position
        comm = InquiryCommArea(function="INQP", account_no="ACCT001234")
        position, comm = handler.get_position(comm)
        
        assert position is not None
        assert comm.response_code == RC_SUCCESS
    
    def test_full_history_inquiry_flow(self, temp_db):
        """
        Test complete history inquiry flow with pagination.
        Traceability: src/programs/online/INQONLN.cbl P400-HISTORY-INQUIRY
        """
        # Setup
        security = SecurityManager(temp_db, "TESTUSER")
        handler = HistoryInquiryHandler(temp_db)
        
        # Security check
        rc, _ = security.authorize("INQHIST", "READ")
        assert rc == RC_SUCCESS
        
        # Get history page 1
        comm = InquiryCommArea(function="INQH", account_no="ACCT001234")
        history, total, comm = handler.get_history(comm, page=0)
        
        assert len(history) == 10
        assert total == 12
        
        # Get history page 2
        history, total, comm = handler.get_history(comm, page=1)
        assert len(history) == 2
    
    def test_unauthorized_access_flow(self, temp_db):
        """
        Test that unauthorized users are blocked.
        Traceability: src/programs/online/INQONLN.cbl lines 82-88
        """
        security = SecurityManager(temp_db, "BADUSER")
        
        # Validation passes (any non-empty user)
        rc, _ = security.validate_user()
        assert rc == RC_SUCCESS
        
        # Authorization fails
        rc, msg = security.authorize("INQONLN", "READ")
        assert rc == RC_NOT_FOUND
        assert "denied" in msg.lower()


# =============================================================================
# Data Integrity Tests
# =============================================================================

class TestDataIntegrity:
    """Tests for sample data integrity."""
    
    def test_sample_accounts_exist(self, temp_db):
        """Verify all sample accounts have data."""
        accounts = ["ACCT001234", "ACCT005678", "ACCT009999"]
        for acct in accounts:
            pos = temp_db.get_position(acct)
            assert pos is not None, f"Account {acct} should exist"
    
    def test_history_ordering(self, temp_db):
        """
        Verify history is ordered by date descending.
        Traceability: src/programs/online/INQHIST.cbl line 134 (ORDER BY TRANS_DATE DESC)
        """
        history = temp_db.get_history("ACCT001234", limit=12)
        dates = [h.trans_date for h in history]
        assert dates == sorted(dates, reverse=True)
    
    def test_transaction_types(self, temp_db):
        """Verify transaction types match expected values."""
        history = temp_db.get_history("ACCT001234", limit=12)
        valid_types = {"BUY", "SELL", "DIV", "XFER"}
        for h in history:
            assert h.trans_type in valid_types


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

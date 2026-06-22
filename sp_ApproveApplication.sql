
CREATE OR ALTER PROCEDURE sp_ApproveApplication
    @ApplicationId VARCHAR(64)
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @Age INT;
    DECLARE @RequestedAmount DECIMAL(14,2);
    DECLARE @Score INT;
    DECLARE @CommissionRate DECIMAL(6,4);
    DECLARE @ApprovedLimit DECIMAL(14,2);
    DECLARE @Commission DECIMAL(14,2);

    SELECT
        @Age = DATEDIFF(YEAR, u.birth_date, GETDATE()),
        @RequestedAmount = a.requested_amount,
        @Score = a.credit_score,
        @CommissionRate = p.commission_rate
    FROM Applications a
    JOIN Users u ON u.user_id = a.user_id
    JOIN CreditProducts p ON p.product_id = a.product_id
    WHERE a.application_id = @ApplicationId;

    SET @ApprovedLimit =
        @RequestedAmount *
        CASE WHEN @Age < 25 THEN 0.55 WHEN @Age < 45 THEN 0.75 ELSE 0.65 END *
        CASE
            WHEN (@Score - 500.0) / 300.0 < 0.35 THEN 0.35
            WHEN (@Score - 500.0) / 300.0 > 1.00 THEN 1.00
            ELSE (@Score - 500.0) / 300.0
        END;

    SET @Commission = @ApprovedLimit * @CommissionRate;

    UPDATE Applications
    SET status = 'Approved',
        approved_limit = @ApprovedLimit
    WHERE application_id = @ApplicationId;

    INSERT INTO TransactionLogs(application_id, operation_type, commission_amount, message, created_at)
    VALUES (@ApplicationId, 'CommissionWriteOff', @Commission, 'Approved by sp_ApproveApplication', GETDATE());
END;

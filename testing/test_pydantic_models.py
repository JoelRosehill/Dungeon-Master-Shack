"""
Test script to verify Pydantic models for Quest, Bid, and Audit objects.
"""
import sys
import os
from datetime import datetime, timedelta

# Add the project root to the path so we can import from entities
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from entities.models import (
    Quest, QuestCreate, QuestUpdate, QuestStatus,
    Bid, BidCreate, BidUpdate, BidStatus,
    Audit, AuditCreate, AuditAction,
    QuestResponse, BidResponse, PaginatedResponse
)


def test_quest_model():
    """Test Quest model validation."""
    print("Testing Quest model...")
    
    # Test valid quest creation
    quest_data = {
        "id": "quest_001",
        "title": "Defeat the Goblin King",
        "description": "Venture into the dark caves and defeat the Goblin King that has been terrorizing the nearby village.",
        "reward": 150.0,
        "required_skills": ["combat", "stealth", "survival"],
        "difficulty": 3,
        "max_participants": 4,
        "created_by": "agent_001",
        "expires_at": datetime.utcnow() + timedelta(days=7)
    }
    
    quest = Quest(**quest_data)
    print(f"✓ Valid quest created: {quest.title}")
    print(f"  Status: {quest.status}")
    print(f"  Reward: {quest.reward}")
    
    # Test validation - negative reward should fail
    try:
        invalid_quest = Quest(
            id="quest_002",
            title="Invalid Quest",
            description="This quest has invalid data",
            reward=-50.0,  # Negative reward
            required_skills=[],
            difficulty=1,
            max_participants=1,
            created_by="agent_001"
        )
        print("✗ Negative reward should have failed validation")
    except Exception as e:
        print(f"✓ Negative reward correctly rejected: {type(e).__name__}")
    
    # Test validation - empty title should fail
    try:
        invalid_quest = Quest(
            id="quest_003",
            title="",  # Empty title
            description="This quest has invalid data",
            reward=100.0,
            required_skills=[],
            difficulty=1,
            max_participants=1,
            created_by="agent_001"
        )
        print("✗ Empty title should have failed validation")
    except Exception as e:
        print(f"✓ Empty title correctly rejected: {type(e).__name__}")
    
    # Test validation - difficulty out of range should fail
    try:
        invalid_quest = Quest(
            id="quest_004",
            title="Invalid Difficulty Quest",
            description="This quest has invalid difficulty",
            reward=100.0,
            required_skills=[],
            difficulty=10,  # Out of range (1-5)
            max_participants=1,
            created_by="agent_001"
        )
        print("✗ Invalid difficulty should have failed validation")
    except Exception as e:
        print(f"✓ Invalid difficulty correctly rejected: {type(e).__name__}")


def test_bid_model():
    """Test Bid model validation."""
    print("\nTesting Bid model...")
    
    # Test valid bid creation
    bid_data = {
        "id": "bid_001",
        "quest_id": "quest_001",
        "agent_id": "agent_002",
        "amount": 75.0,
        "proposal": "I will gather a party of skilled adventurers to infiltrate the goblin caves and defeat the king using stealth and superior tactics.",
        "estimated_duration": 5.5
    }
    
    bid = Bid(**bid_data)
    print(f"✓ Valid bid created: {bid.agent_id} bidding {bid.amount} on quest {bid.quest_id}")
    print(f"  Status: {bid.status}")
    
    # Test validation - negative amount should fail
    try:
        invalid_bid = Bid(
            id="bid_002",
            quest_id="quest_001",
            agent_id="agent_002",
            amount=-25.0,  # Negative amount
            proposal="Invalid bid with negative amount",
            estimated_duration=2.0
        )
        print("✗ Negative amount should have failed validation")
    except Exception as e:
        print(f"✓ Negative amount correctly rejected: {type(e).__name__}")
    
    # Test validation - empty proposal should fail
    try:
        invalid_bid = Bid(
            id="bid_003",
            quest_id="quest_001",
            agent_id="agent_002",
            amount=50.0,
            proposal="",  # Empty proposal
            estimated_duration=2.0
        )
        print("✗ Empty proposal should have failed validation")
    except Exception as e:
        print(f"✓ Empty proposal correctly rejected: {type(e).__name__}")


def test_audit_model():
    """Test Audit model validation."""
    print("\nTesting Audit model...")
    
    # Test valid audit creation
    audit_data = {
        "id": "audit_001",
        "action": AuditAction.QUEST_CREATED,
        "entity_type": "quest",
        "entity_id": "quest_001",
        "performed_by": "agent_001",
        "changes": {
            "title": "Defeat the Goblin King",
            "reward": 150.0,
            "difficulty": 3
        }
    }
    
    audit = Audit(**audit_data)
    print(f"✓ Valid audit created: {audit.action} on {audit.entity_type} {audit.entity_id}")
    print(f"  Performed by: {audit.performed_by}")
    
    # Test validation - invalid action type should fail
    try:
        invalid_audit = Audit(
            id="audit_002",
            action="invalid_action",  # Invalid action
            entity_type="quest",
            entity_id="quest_001",
            performed_by="agent_001",
            changes={}
        )
        print("✗ Invalid action should have failed validation")
    except Exception as e:
        print(f"✓ Invalid action correctly rejected: {type(e).__name__}")


def test_quest_update():
    """Test QuestUpdate model (partial updates)."""
    print("\nTesting QuestUpdate model...")
    
    # Test partial update
    update_data = {
        "title": "Updated: Defeat the Goblin King",
        "reward": 200.0
    }
    
    quest_update = QuestUpdate(**update_data)
    print(f"✓ Valid quest update: {quest_update.title}, reward: {quest_update.reward}")
    
    # Test validation - invalid difficulty in update should fail
    try:
        invalid_update = QuestUpdate(
            difficulty=10  # Out of range
        )
        print("✗ Invalid difficulty in update should have failed validation")
    except Exception as e:
        print(f"✓ Invalid difficulty in update correctly rejected: {type(e).__name__}")


def test_bid_update():
    """Test BidUpdate model (partial updates)."""
    print("\nTesting BidUpdate model...")
    
    # Test partial update
    update_data = {
        "amount": 100.0,
        "status": BidStatus.ACCEPTED
    }
    
    bid_update = BidUpdate(**update_data)
    print(f"✓ Valid bid update: amount: {bid_update.amount}, status: {bid_update.status}")
    
    # Test validation - negative amount in update should fail
    try:
        invalid_update = BidUpdate(
            amount=-50.0  # Negative amount
        )
        print("✗ Negative amount in update should have failed validation")
    except Exception as e:
        print(f"✓ Negative amount in update correctly rejected: {type(e).__name__}")


def main():
    """Run all tests."""
    print("Running Pydantic model tests for Shack economy entities...\n")
    
    test_quest_model()
    test_bid_model()
    test_audit_model()
    test_quest_update()
    test_bid_update()
    
    print("\n✅ All Pydantic model tests completed!")


if __name__ == "__main__":
    main()